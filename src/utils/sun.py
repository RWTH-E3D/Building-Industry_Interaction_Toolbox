"""This module computes solar geometry and the total irradiance on tilted surfaces.

The calculations are based on Duffie & Beckman, with modifications published by Perez et al.
The functions in this module include:
    • get_sun_geometry: Compute solar geometry (hour angle, declination, zenith angle, etc.).
    • get_solar_gains: Calculate solar gains (radiation) on tilted surfaces.
    • get_incidence_angle: Compute the incidence angle on a tilted surface.
    • get_total_radiation_tilted_surface: Calculate beam, diffuse, and reflected radiation components.
"""

import math
from typing import Tuple

import numpy as np
import pandas as pd


def get_solar_gains(
    initial_time: int,
    time_discretization: int,
    time_steps: int,
    time_zone: int,
    location: Tuple[float, float],
    altitude: float,
    beta: list,
    gamma: list,
    beam: pd.Series,
    diffuse: pd.Series,
    albedo: float,
) -> np.ndarray:
    """Calculate solar gains on tilted surfaces over a given period.

    Args:
        initial_time (int): Time in seconds passed since January 1st, 00:00:00.
        time_discretization (int): Time step in seconds.
        time_steps (int): Total number of time steps.
        time_zone (int): Local time zone offset.
        location (Tuple[float, float]): The (latitude, longitude) of the location.
        altitude (float): Altitude in meters.
        beta (list): List of surface tilt angles (in degrees) for each surface.
        gamma (list): List of surface azimuth angles (in degrees) for each surface.
        beam (np.ndarray): Array of beam (direct) radiation values.
        diffuse (np.ndarray): Array of diffuse radiation values.
        albedo (float): Ground reflectance.

    Returns:
        np.ndarray: Solar gains for each surface over the time period.
    """
    # Get solar geometry for the entire period.
    omega, delta, theta_z, airmass, extraterrestrial = get_sun_geometry(
        initial_time=initial_time,
        time_discretization=time_discretization,
        time_steps=time_steps,
        time_zone=time_zone,
        location=location,
        altitude=altitude,
    )

    # Convert DNI (passed as 'beam') to beam horizontal irradiance (DHI's beam component)
    # The get_total_radiation_tilted_surface function expects beam horizontal for its internal calculations.
    cos_theta_z_rad = np.cos(np.radians(theta_z))
    beam_horizontal = beam * np.maximum(0, cos_theta_z_rad)

    results = []
    for i in range(len(gamma)):
        # Compute incidence angle for the current surface
        _, theta = get_incidence_angle(beta[i], gamma[i], location[0], omega, delta)
        # Calculate radiation on the tilted surface
        radiation = get_total_radiation_tilted_surface(
            theta=theta,
            theta_z=theta_z,
            beam_radiation=beam_horizontal, # Use the corrected horizontal beam radiation
            diffuse_radiation=diffuse,
            airmass=airmass,
            extraterrestrial_irradiance=extraterrestrial,
            beta=beta[i],
            albedo=albedo,
        )
        results.append(radiation)

    return np.array(results)


def get_sun_geometry(
    initial_time: int,
    time_discretization: int,
    time_steps: int,
    time_zone: int = 1,
    location: Tuple[float, float] = (50.76, 6.07),
    altitude: float = 0,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Compute solar geometry parameters over a given period.

    Args:
        initial_time (int): Time in seconds passed since January 1st, 00:00:00.
        time_discretization (int): Time step in seconds.
        time_steps (int): Total number of time steps.
        time_zone (int, optional): Time zone offset. Defaults to 1.
        location (Tuple[float, float], optional): (latitude, longitude) of the location. Defaults to (50.76, 6.07).
        altitude (float, optional): Altitude in meters. Defaults to 0.

    Returns:
        Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
            A tuple containing:
                - omega (np.ndarray): Hour angle in degrees.
                - delta (np.ndarray): Solar declination in degrees.
                - theta_z (np.ndarray): Zenith angle in degrees.
                - airmass (np.ndarray): Airmass.
                - extraterrestrial (np.ndarray): Extraterrestrial irradiance.
    """
    pi = math.pi
    latitude, longitude = location

    # Create time array (in seconds)
    times = (
        np.linspace(0, time_steps - 1, num=time_steps) * time_discretization
        + initial_time
    )

    # Calculate day number and standard time (in hours)
    day_number = times / (3600 * 24)
    standard_time = times / 3600 - np.floor(day_number) * 24

    # Calculate B from Equation 1.4.2 (Duffie & Beckman)
    B = 360 / 365.26 * day_number
    B_rad = np.radians(B)
    cosB = np.cos(B_rad)
    sinB = np.sin(B_rad)
    cos2B = np.cos(2 * B_rad)
    sin2B = np.sin(2 * B_rad)

    # Equation of time (in minutes)
    E = (229.2 / 60) * (
        0.000075
        + 0.001868 * cosB
        - 0.032077 * sinB
        - 0.014615 * cos2B
        - 0.040890 * sin2B
    )

    # Standard meridian for the given time zone
    lambda_standard = time_zone * 15

    # Convert local time to solar time (in hours)
    solar_time = standard_time + 4 * (longitude - lambda_standard) / 60 + E - 0.5

    # Hour angle (omega)
    omega = (360 / 24) * (solar_time - 12)
    omega = np.where(omega < -180, omega + 360, omega)
    omega = np.where(omega > 180, omega - 360, omega)
    omega_rad = np.radians(omega)

    # Solar declination (delta)
    delta = 23.45 * np.sin((284 + day_number) / 365 * 2 * pi)
    delta_rad = np.radians(delta)

    # Zenith angle (theta_z)
    latitude_rad = math.radians(latitude)
    cos_phi = math.cos(latitude_rad)
    sin_phi = math.sin(latitude_rad)
    cos_delta = np.cos(delta_rad)
    sin_delta = np.sin(delta_rad)
    cos_omega = np.cos(omega_rad)
    cos_theta_z = np.maximum(0, cos_phi * cos_delta * cos_omega + sin_delta * sin_phi)
    theta_z_rad = np.arccos(cos_theta_z)
    theta_z = np.degrees(theta_z_rad)

    # Airmass calculation
    airmass = np.exp(-0.0001184 * altitude) / (
        cos_theta_z + 0.5057 * np.power(96.08 - theta_z, -1.634)
    )

    # Extraterrestrial irradiance (Gsc = 1367 W/m²)
    Gsc = 1367
    extraterrestrial = Gsc * (
        1.000110
        + 0.034221 * cosB
        + 0.001280 * sinB
        + 0.000719 * cos2B
        + 0.000077 * sin2B
    )

    return omega, delta, theta_z, airmass, extraterrestrial


def get_incidence_angle(
    beta: float, gamma: float, latitude: float, omega: np.ndarray, delta: np.ndarray
) -> Tuple[np.ndarray, np.ndarray]:
    """Compute the incidence angle on a tilted surface.

    Args:
        beta (float): Tilt angle of the surface in degrees.
        gamma (float): Azimuth angle of the surface in degrees.
        latitude (float): Latitude of the location in degrees.
        omega (np.ndarray): Hour angle in degrees.
        delta (np.ndarray): Solar declination in degrees.

    Returns:
        Tuple[np.ndarray, np.ndarray]:
            A tuple containing:
                - cos_theta (np.ndarray): Cosine of the incidence angle.
                - theta (np.ndarray): Incidence angle in degrees.
    """
    beta_rad = math.radians(beta)
    latitude_rad = math.radians(latitude)
    gamma_rad = math.radians(gamma)
    delta_rad = np.radians(delta)
    omega_rad = np.radians(omega)

    sin_beta = math.sin(beta_rad)
    cos_beta = math.cos(beta_rad)
    sin_delta = np.sin(delta_rad)
    cos_delta = np.cos(delta_rad)
    sin_latitude = math.sin(latitude_rad)
    cos_latitude = math.cos(latitude_rad)
    sin_gamma = math.sin(gamma_rad)
    cos_gamma = math.cos(gamma_rad)
    sin_omega = np.sin(omega_rad)
    cos_omega = np.cos(omega_rad)

    cos_theta = (
        sin_delta * sin_latitude * cos_beta
        - sin_delta * cos_latitude * sin_beta * cos_gamma
        + cos_delta * cos_latitude * cos_beta * cos_omega
        + cos_delta * sin_latitude * sin_beta * cos_gamma * cos_omega
        + cos_delta * sin_beta * sin_gamma * sin_omega
    )
    cos_theta = np.maximum(cos_theta, 0)

    theta_rad = np.arccos(cos_theta)
    theta = np.degrees(theta_rad)

    return cos_theta, theta


def get_total_radiation_tilted_surface(
    theta: np.ndarray,
    theta_z: np.ndarray,
    beam_radiation: np.ndarray,
    diffuse_radiation: np.ndarray,
    airmass: np.ndarray,
    extraterrestrial_irradiance: np.ndarray,
    beta: float,
    albedo: float,
) -> np.ndarray:
    """Compute the total radiation on a tilted surface including beam, diffuse, and reflected components.

    Args:
        theta (np.ndarray): Incidence angle in degrees for the surface.
        theta_z (np.ndarray): Zenith angle in degrees.
        beam_radiation (np.ndarray): Direct (beam) radiation.
        diffuse_radiation (np.ndarray): Diffuse radiation.
        airmass (np.ndarray): Airmass.
        extraterrestrial_irradiance (np.ndarray): Extraterrestrial irradiance.
        beta (float): Surface tilt angle in degrees.
        albedo (float): Ground reflectance.

    Returns:
        np.ndarray: Total radiation on the tilted surface.
    """
    # Perez model coefficients for tilted surface radiation
    f_coefficients = np.array(
        [
            [-0.0083117, 0.5877285, -0.0620636, -0.0596012, 0.0721249, -0.0220216],
            [0.1299457, 0.6825954, -0.1513752, -0.0189325, 0.0659650, -0.0288748],
            [0.3296958, 0.4868735, -0.2210958, 0.0554140, -0.0639588, -0.0260542],
            [0.5682053, 0.1874525, -0.2951290, 0.1088631, -0.1519229, -0.0139754],
            [0.8730280, -0.3920403, -0.3616149, 0.2255647, -0.4620442, 0.0012448],
            [1.1326077, -1.2367284, -0.4118494, 0.2877813, -0.8230357, 0.0558651],
            [1.0601591, -1.5999137, -0.3589221, 0.2642124, -1.1272340, 0.1310694],
            [0.6777470, -0.3272588, -0.2504286, 0.1561313, -1.3765031, 0.2506212],
        ]
    )

    # Convert angles to radians.
    theta_rad = np.radians(theta)
    theta_z_rad = np.radians(theta_z)
    cos_theta_z = np.cos(theta_z_rad)
    cos_theta = np.cos(theta_rad)
    a = np.maximum(cos_theta, 0)
    b = np.maximum(cos_theta_z, 0.087)

    # Calculate the sky clearness (epsilon) using Perez's model.
    kappa = 1.041
    theta_z_rad_cubed = np.power(theta_z_rad, 3)
    beam_ratio = beam_radiation / b
    temp = np.zeros_like(theta)
    mask = diffuse_radiation > 0
    temp[mask] = beam_ratio[mask] / diffuse_radiation[mask]
    epsilon = (1 + temp + kappa * theta_z_rad_cubed) / (1 + kappa * theta_z_rad_cubed)

    # Determine the clear sky category.
    epsilon_category = np.zeros_like(epsilon, dtype=int)
    epsilon_category[(epsilon >= 1.065) & (epsilon < 1.23)] = 1
    epsilon_category[(epsilon >= 1.23) & (epsilon < 1.50)] = 2
    epsilon_category[(epsilon >= 1.50) & (epsilon < 1.95)] = 3
    epsilon_category[(epsilon >= 1.95) & (epsilon < 2.80)] = 4
    epsilon_category[(epsilon >= 2.80) & (epsilon < 4.50)] = 5
    epsilon_category[(epsilon >= 4.50) & (epsilon < 6.20)] = 6
    epsilon_category[epsilon >= 6.20] = 7

    # Compute brightness factor (Delta)
    Delta = diffuse_radiation * airmass / extraterrestrial_irradiance

    # Perez coefficients F1 and F2.
    F1 = np.maximum(
        f_coefficients[epsilon_category, 0]
        + f_coefficients[epsilon_category, 1] * Delta
        + f_coefficients[epsilon_category, 2] * theta_z_rad,
        0,
    )
    F2 = (
        f_coefficients[epsilon_category, 3]
        + f_coefficients[epsilon_category, 4] * Delta
        + f_coefficients[epsilon_category, 5] * theta_z_rad
    )

    # Diffuse radiation on the tilted surface.
    beta_rad = math.radians(beta)
    cos_beta = math.cos(beta_rad)
    sin_beta = math.sin(beta_rad)
    diffuse_rad_tilt = diffuse_radiation * (
        ((1 - F1) * (1 + cos_beta) / 2) + (F1 * a / b) + (F2 * sin_beta)
    )

    # Direct radiation on the tilted surface.
    direct_rad_tilt = beam_radiation * a / b

    # Reflected radiation from the ground.
    total_solar_rad = beam_radiation + diffuse_radiation
    reflected_rad_tilt = total_solar_rad * albedo * (1 - cos_beta) / 2

    total_rad_tilt = diffuse_rad_tilt + direct_rad_tilt + reflected_rad_tilt
    return total_rad_tilt
