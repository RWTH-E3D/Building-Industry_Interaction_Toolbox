"""Auxiliary peak analysis for district heating and waste heat systems.

This module provides tools for analyzing peak loads in energy systems,
particularly focusing on the difference between heating demand
and available waste heat (auxiliary heating requirement).
"""

from pathlib import Path

import pandas as pd


def parse_datetime_col(series: pd.Series, year: int, dayfirst_mode: str) -> pd.DatetimeIndex:
    """
    Handles entries with 24:00:00 by shifting them to 00:00:00 of the following day.
    Expects formats like DD/MM HH:MM:SS or MM/DD HH:MM:SS.
    """
    s = series.astype(str).str.strip()

    # Mark rows with 24:00:00 and initially set time to 00:00:00
    mask_24 = s.str.endswith("24:00:00")
    s.loc[mask_24] = s.loc[mask_24].str.replace("24:00:00", "00:00:00", regex=False)



    # dayfirst logic
    if dayfirst_mode == "true":
        order = ["%d/%m %H:%M:%S"]
    elif dayfirst_mode == "false":
        order = ["%m/%d %H:%M:%S"]
    else:  # auto: try both
        order = ["%d/%m %H:%M:%S", "%m/%d %H:%M:%S"]

    dt = None
    last_err = None
    for fmt in order:
        try:
            dt = pd.to_datetime(
                f"{year} " + s,
                format=f"%Y {fmt}",
                errors="raise"
            )
            break
        except Exception as e:
            last_err = e
            dt = None

    if dt is None:
        # Fallback generic (without deprecated argument)
        dt = pd.to_datetime(s + f" {year}", errors="coerce")
    if dt.isna().any():
        bad = s[dt.isna()].iloc[:3].tolist()
        raise ValueError(f"Failed to parse some Date/Time values (examples: {bad}) ; last_error={last_err}")

    # +1 day for former 24:00:00 entries
    if mask_24.any():
        dt.loc[mask_24] = dt.loc[mask_24] + pd.Timedelta(days=1)

    return dt

def discover_cols(df: pd.DataFrame) -> tuple[str, str]:
    """Discover district heating and waste heat column names.

    Args:
        df: DataFrame to search for columns.

    Returns:
        Tuple of (district_heating_col, waste_heat_col) names.

    Raises:
        KeyError: If required columns are not found.
    """
    dh_candidates = [c for c in df.columns if "DistrictHeating" in c or "District Heating" in c]
    wh_candidates = [c for c in df.columns if "Waste Heat" in c or "WasteHeat" in c or "Waste_Heat" in c]
    if not dh_candidates or not wh_candidates:
        raise KeyError("Could not find DistrictHeating and/or Waste Heat columns.")
    return dh_candidates[0], wh_candidates[0]


def ensure_hourly_index(index: pd.DatetimeIndex) -> float:
    """Calculate time step in hours from datetime index.

    Args:
        index: DatetimeIndex to analyze.

    Returns:
        Time step in hours (e.g., 1.0 for hourly data).
    """
    diffs = index.to_series().diff().dropna()
    if diffs.empty:
        return 1.0
    step = diffs.mode()[0]
    return step.total_seconds() / 3600.0


def compute_aux(df: pd.DataFrame, dh_col: str, wh_col: str) -> pd.Series:
    """Compute auxiliary heating requirement.

    Args:
        df: DataFrame containing heating data.
        dh_col: Column name for district heating demand.
        wh_col: Column name for waste heat supply.

    Returns:
        Series with auxiliary heating values (DH - WH, clipped to >= 0).
    """
    return (df[dh_col] - df[wh_col]).clip(lower=0.0)


def pick_clip_level(
    x: pd.Series, percentile: float = 0.95, cap_kw: float | None = None
) -> tuple[float, dict[str, float | None]]:
    """Determine clipping threshold for peak events.

    Args:
        x: Series of values to analyze.
        percentile: Percentile for threshold (default: 0.95).
        cap_kw: Optional hard cap in kW.

    Returns:
        Tuple of (clip_level, details_dict) where details_dict contains
        quantile, peak90, and cap_kw values.
    """
    q = float(x.quantile(percentile))
    peak90 = 0.9 * float(x.max())
    clip = min(q, peak90) if cap_kw is None else min(q, peak90, float(cap_kw))
    return clip, {"quantile": q, "peak90": peak90, "cap_kw": cap_kw}


def peak_events(series: pd.Series, threshold: float, step_h: float) -> pd.DataFrame:
    """Identify continuous peak events above threshold.

    Args:
        series: Time series to analyze.
        threshold: Minimum value to be considered a peak event.
        step_h: Time step in hours.

    Returns:
        DataFrame with columns: start, end, duration_h, max_kWh, exceedance_kWh.
    """
    above = series > threshold
    if not above.any():
        return pd.DataFrame(columns=["start","end","duration_h","max_kWh","exceedance_kWh"])
    groups = (above.ne(above.shift()).cumsum())[above]
    events = []
    for _, seg in series[above].groupby(groups):
        events.append({
            "start": seg.index[0],
            "end": seg.index[-1],
            "duration_h": len(seg) * step_h,
            "max_kWh": float(seg.max()),
            "exceedance_kWh": float(((seg - threshold).clip(lower=0)).sum() * step_h),
        })
    return pd.DataFrame(events)


def weekly_maxima(series: pd.Series, week_freq: str = "W-MON") -> pd.DataFrame:
    """
    Determines per week:
    - Peak value (Max),
    - Timestamp when the peak occurred,
    - Week window (start/end).
    week_freq 'W-MON' => Week start Monday (EU convention).
    """
    # Peak value per week
    wk_max = series.resample(week_freq).max().to_frame("Aux_kWh")
    # Timestamp of peak per week
    wk_idx = series.groupby(pd.Grouper(freq=week_freq)).idxmax().to_frame("timestamp")

    out = wk_max.join(wk_idx, how="left")
    # Start/end of respective week periods
    periods = series.resample(week_freq)
    out["week_end"] = periods.max().index
    # start = week_end - (duration of a week) + step
    # Robust determination of week start:
    out["week_start"] = out["week_end"] - pd.to_timedelta(7, unit="D") + pd.to_timedelta(1, unit="ns")
    # Column order
    out = out.reset_index(drop=True)[["week_start", "week_end", "timestamp", "Aux_kWh"]]
    return out


def weekly_peak_periods(series: pd.Series, threshold: float, step_h: float, week_freq: str = "W-MON") -> pd.DataFrame:
    """Find the strongest contiguous exceedance period per week.

    Finds the strongest contiguous exceedance period (> threshold) per week,
    evaluated by exceedance energy, then max value.

    Args:
        series: Time series to analyze.
        threshold: Minimum value to be considered a peak event.
        step_h: Time step in hours.
        week_freq: Week frequency string (default: "W-MON" for Monday-start weeks).

    Returns:
        DataFrame with columns: week_start, week_end, start, end, duration_h,
        max_kWh, exceedance_kWh.
    """
    rows = []
    # Group by weeks
    for _, seg in series.groupby(pd.Grouper(freq=week_freq)):
        if seg.empty:
            continue
        ev = peak_events(seg, threshold, step_h=step_h)
        if ev.empty:
            # No exceedance in this week
            rows.append({
                "week_start": seg.index.min(),
                "week_end": seg.index.max(),
                "start": pd.NaT,
                "end": pd.NaT,
                "duration_h": 0.0,
                "max_kWh": 0.0,
                "exceedance_kWh": 0.0,
            })
            continue
        # Select strongest event
        best = ev.sort_values(["exceedance_kWh", "max_kWh"], ascending=False).iloc[0].to_dict()
        best["week_start"] = seg.index.min()
        best["week_end"] = seg.index.max()
        rows.append(best)
    return pd.DataFrame(rows)


def run_aux_peak_analysis(
    csv_path: str | Path,
    year: int = 2024,
    percentile: float = 0.95,
    cap_kw: float | None = None,
    dayfirst: str = "auto",
    outdir: str | Path | None = None
) -> None:
    """Run comprehensive auxiliary peak analysis on district heating data.

    Analyzes the difference between district heating demand and waste heat supply
    (auxiliary heating requirement) and generates various reports including daily,
    weekly, and monthly peaks, as well as continuous peak events.

    Args:
        csv_path: Path to the CSV input file containing district heating and waste heat data.
        year: Year for timestamp parsing (default: 2024).
        percentile: Percentile for determining the clip level threshold (default: 0.95).
        cap_kw: Optional hard cap in kW for the clip level.
        dayfirst: Date parsing mode - "true", "false", or "auto" (default: "auto").
        outdir: Output directory for results. If None, uses the same directory as csv_path.

    Raises:
        KeyError: If required columns are not found in the CSV file.
        ValueError: If datetime parsing fails.

    Outputs:
        Creates the following files in the output directory:
        - aux_timeseries.csv: Complete time series with calculated auxiliary values
        - peaks_top10.csv: Top 10 peak values
        - daily_peaks.csv: Daily maximum values
        - weekly_peaks.csv: Weekly maximum values (excluding first calendar day)
        - monthly_peaks.csv: Monthly maximum values
        - peak_events.csv: Continuous events above clip level
        - weekly_peak_periods.csv: Weekly peak periods above clip level
        - clip_level.txt: Summary of analysis parameters and results
    """
    csv_path = Path(csv_path)
    outdir_path = Path(outdir) if outdir else csv_path.parent
    outdir_path.mkdir(parents=True, exist_ok=True)

    raw = pd.read_csv(csv_path)
    if "Date/Time" not in raw.columns:
        raise KeyError("Expected a 'Date/Time' column.")
    raw["ts"] = parse_datetime_col(raw["Date/Time"], year, dayfirst)
    df = raw.set_index("ts").drop(columns=["Date/Time"]).sort_index()

    dh_col, wh_col = discover_cols(df)
    step_h = ensure_hourly_index(df.index)

    df["Aux_kWh"] = compute_aux(df, dh_col, wh_col)
    df.to_csv(outdir_path / "aux_timeseries.csv")

    # Time window without first calendar day for weekly evaluations
    first_day_start = df.index[0].normalize()
    df_wo_day1 = df.loc[df.index >= (first_day_start + pd.Timedelta(days=1))]


    global_peak_ts = df["Aux_kWh"].idxmax()
    global_peak_val = float(df.loc[global_peak_ts, "Aux_kWh"])

    top10 = df["Aux_kWh"].nlargest(10).reset_index()
    top10.columns = ["timestamp", "Aux_kWh"]
    top10.to_csv(outdir_path / "peaks_top10.csv", index=False)

    daily = df["Aux_kWh"].resample("D").max().to_frame("Aux_kWh")
    daily.to_csv(outdir_path / "daily_peaks.csv")
    monthly = df["Aux_kWh"].resample("MS").max().to_frame("Aux_kWh")
    monthly.to_csv(outdir_path / "monthly_peaks.csv")

    # --- NEW: Weekly Peaks (Maxima) ---

    # Weekly Peaks (Maxima) WITHOUT first day
    weekly = weekly_maxima(df_wo_day1["Aux_kWh"], week_freq="W-MON")
    weekly.to_csv(outdir_path / "weekly_peaks.csv", index=False)

    clip, details = pick_clip_level(df["Aux_kWh"], percentile=percentile, cap_kw=cap_kw)
    events = peak_events(df["Aux_kWh"], clip, step_h=step_h)
    events.to_csv(outdir_path / "peak_events.csv", index=False)

    # --- NEW: Weekly Peak Periods Above Clip Level ---
    # Weekly Peak Periods Above Clip Level WITHOUT first day
    weekly_periods = weekly_peak_periods(
        df_wo_day1["Aux_kWh"], threshold=clip, step_h=step_h, week_freq="W-MON"
    )
    weekly_periods.to_csv(outdir_path / "weekly_peak_periods.csv", index=False)

    with open(outdir_path / "clip_level.txt", "w", encoding="utf-8") as f:
        f.write(f"P_clip (kW equiv.) = {clip:.3f}\n")
        f.write(f"percentile = {percentile}, quantile_value = {details['quantile']:.3f}\n")
        f.write(f"0.9*max = {details['peak90']:.3f}\n")
        f.write(f"cap_kw = {details['cap_kw']}\n")
        f.write(f"GLOBAL PEAK Aux = {global_peak_val:.3f} at {global_peak_ts}\n")
        f.write(f"#Events above threshold = {len(events)}\n")
        f.write(f"#Weekly periods above threshold (any) = {(weekly_periods['duration_h'] > 0).sum()}\n")

    print("=== SUMMARY ===")
    print(f"Global Aux peak: {global_peak_val:.3f} at {global_peak_ts}")
    print(f"Chosen P_clip ~ {clip:.3f} (percentile {percentile})")
    print(f"Weekly peaks saved to: {outdir_path / 'weekly_peaks.csv'}")
    print(f"Weekly peak periods saved to: {outdir_path / 'weekly_peak_periods.csv'}")
    print(f"Outputs in: {outdir_path}")

