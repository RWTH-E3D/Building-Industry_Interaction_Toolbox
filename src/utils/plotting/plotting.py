"""This module contains helper functions for plotting."""

import os
from typing import List, Optional

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd


class Plotter:
    """A class for creating and managing plots.

    Args:
        target_dir (str): The directory where the plots will be saved.
        experiment_id (str): An identifier for the experiment associated with the plots.

    Attributes:
        target_dir (str): The directory where the plots will be saved.
        experiment_id (str): An identifier for the experiment associated with the plots.
        figure (plt.figure): The matplotlib figure object for the plot.
        file_name (str): The name of the plot file.
        subplots (list of subplots): A list of subplot objects within the figure.

    Examples:
        # initialize Plotter.
        pltr = Plotter(target_dir='path/to/plots', experiment_id='experiment_01')

        # create new matplotlib figure.
        pltr.create_figure(name='figure name', width_inches=32, length_inches=14, font_size=18)

        # create new subplot within matplotlib figure.
        pltr.create_subplot(rows=1, cols=1, position=1, title='subplot title')

        # plot timeseries within specified subplot.
        pltr.plot_timeseries(series=df[var], subplot_index=0)

        # format specified subplot.
        pltr.label_subplot(subplot_index=0, xlabel='time', ylabel=df[var].name, date_format='%d-%m-%y', legend=True)

        # save figure as file.
        pltr.save_figure(file_format='png')
    """

    def __init__(self, target_dir: str, experiment_id: str) -> None:
        self.target_dir: str = target_dir
        self.experiment_id: str = experiment_id
        self.figure: Optional[plt.Figure] = None
        self.file_name: Optional[str] = None
        self.subplots: List[plt.Axes] = []

    def create_figure(self, name: str, style: str) -> None:
        """Creates a new matplotlib figure for plotting.

        Args:
            name (str): The name of the figure.
            style (str): The directory and file name of a .mplstyle file for rc parameter settings in matplotlib.

        Returns:
            None: -

        """
        plt.style.use(style)

        self.figure = plt.figure()
        self.figure.name = name
        self.subplots = []

    def save_figure(self, file_format: str) -> None:
        """Saves the current figure to a file.

        Args:
            file_format (str): The file format of the figure to be saved (e.g. 'png', 'svg').

        Returns:
            None: -

        Raises:
            ValueError: If no figure has been created yet.

        Notes:
            - The file is saved in a directory that is predefined by the initialization of the Plotter object and the
            figure name to 'target_dir/experiment_id/plots/figure_name.file_format'.

        """
        if self.figure is None:
            raise ValueError("No figure has been created. Call create_figure() first.")

        os.makedirs(
            os.path.join(self.target_dir, self.experiment_id, "plots"), exist_ok=True
        )
        figure_file = os.path.join(
            self.target_dir,
            self.experiment_id,
            "plots",
            f"{self.figure.get_label()}.{file_format}",
        )
        self.figure.savefig(figure_file, bbox_inches="tight")
        plt.close()

    def create_subplot(
        self,
        rows: int = 1,
        cols: int = 1,
        position: int = 1,
        sharex: Optional[plt.subplot] = None,
        sharey: Optional[plt.subplot] = None,
        title: Optional[str] = None,
    ) -> None:
        """Creates a new subplot within the current figure.

        Args:
            rows (int): The number of rows of subplots within the figure.
            cols (int): The number of columns of subplots within the figure.
            position (int): The position of the new subplot within the figure.
            sharex (plt.subplot): A reference to another subplot with which the new subplot shares its x-axis with.
            sharey (plt.subplot): A reference to another subplot with which the new subplot shares its y-axis with.
            title (str): The title of the new subplot.

        Returns:
            None: -

        Raises:
            ValueError: If no figure has been created yet.

        Notes:
            - The number of rows and columns of subplots within the figure need to be set at first subplot creation.
            - The references to share x- or y-axes between subplots can be given by referencing subplot objects using
            the subplots list of the Plotter class (e.g. sharey=pltr.subplots[subplot_index])

        """
        if self.figure is None:
            raise ValueError("No figure has been created. Call create_figure() first.")

        ax = self.figure.add_subplot(rows, cols, position, sharex=sharex, sharey=sharey)
        if title:
            ax.set_title(title)
        self.subplots.append(ax)

    def label_subplot(
        self,
        subplot_index: Optional[int] = None,
        xlabel: Optional[str] = None,
        ylabel: Optional[str] = None,
        date_format: Optional[str] = None,
        legend: bool = True,
    ) -> None:
        """Lables a specified subplot within the current figure.

        Args:
            subplot_index (int): A reference index to specify the subplot within the subplots list of the Plotter class
            object to be labeled.
            xlabel (str): The label for the x-axis of the specified subplot.
            ylabel (str): The label for the y-axis of the specified subplot.
            date_format (str): The format to display dates on the x-axis of a timeseries plot.
            legend (bool): An option to show or hide the legend of the specified subplot.

        Returns:
            None: -

        Raises:
            ValueError: If no figure has been created yet.
            ValueError: If the subplot index is out of range.

        """
        if self.figure is None:
            raise ValueError("No figure has been created. Call create_figure() first.")

        if subplot_index is None:
            ax = self.figure.gca()
        elif 0 <= subplot_index < len(self.subplots):
            ax = self.subplots[subplot_index]
        else:
            raise ValueError(f"Invalid subplot index: {subplot_index}")

        if date_format:
            ax.xaxis.set_major_formatter(mdates.DateFormatter(date_format))
            plt.gcf().autofmt_xdate()

        if xlabel:
            ax.set_xlabel(xlabel)
        if ylabel:
            ax.set_ylabel(ylabel)

        if legend:
            ax.legend()
        else:
            ax.legend().set_visible(False)

    def _get_subplot(self, subplot_index: Optional[int] = None) -> plt.Axes:
        """Retrieves either a specific subplot based on provided reference index or the current axes object.

        Args:
            subplot_index (int): A reference index to specify the subplot within the subplots list of the Plotter class
            object.

        Returns:
            plt.Axes: The requested subplot or current axes object.

        Raises:
            ValueError: If no figure has been created yet.
            ValueError: If the subplot index is out of range.

        """
        if self.figure is None:
            raise ValueError("No figure has been created. Call create_figure() first.")

        if subplot_index is None:
            return self.figure.gca()
        elif 0 <= subplot_index < len(self.subplots):
            return self.subplots[subplot_index]
        else:
            raise ValueError(f"Invalid subplot index: {subplot_index}")

    # TIMESERIES PLOT
    def plot_timeseries(
        self, series: pd.Series, subplot_index: Optional[int] = None
    ) -> None:
        """Plots a line plot of a timeseries in a specified subplot.

        Args:
            series (pd.Series): The timeseries data to be plotted in the specified subplot.
            subplot_index (int): A reference index to specify the subplot within the subplots list of the Plotter class
            object to be used for the plot.

        Returns:
            None: -

        Notes:
            - If a subplot is not specified by a subplot_index, the plot is added to the current subplot.

        """
        ax = self._get_subplot(subplot_index=subplot_index)
        ax.plot(series.index, series, label=series.name)

    # SCATTER FOR MASK OF TIMESERIES PLOT
    def plot_timeseries_mask(
        self,
        series: pd.Series,
        mask: pd.Series,
        subplot_index: Optional[int] = None,
        marker: str = "o",
        size: int = 11,
        color: str = "red",
    ) -> None:
        """Plots a scatter plot of a timeseries mask in a specified subplot.

        Args:
            series (pd.Series): The timeseries data to be masked and plotted in the specified subplot.
            mask (pd.Series): A binary mask series where True indicates datapoints to be plotted.
            subplot_index (int): A reference index to specify the subplot within the subplots list of the Plotter class
            object to be used for the plot.
            marker (str): The marker type of the plot (e.g. 'o', 's')
            size (int): The size of the markers of the plot.
            color (str): The color of the markers of the plot.

        Returns:
            None: -

        Notes:
            - If a subplot is not specified by a subplot_index, the plot is added to the current subplot.
            - The series and mask are automatically aligned by datetime index.

        """
        ax = self._get_subplot(subplot_index=subplot_index)

        # handling in case of series and mask with different lengths
        aligned_mask = pd.Series(index=series.index, data=False)
        aligned_mask[mask.index] = mask.any(axis=1)

        marked_series = series[aligned_mask]

        ax.scatter(
            marked_series.index,
            marked_series,
            marker=marker,
            s=size,
            c=color,
            edgecolors="#646567",
            zorder=3,
            label=mask.name,
        )

    # SCATTER PLOT FOR TIMESERIES DATA
    def plot_timeseries_scatter(
        self, series: pd.Series, subplot_index: Optional[int] = None
    ) -> None:
        """Plots a scatter plot of a timeseries in a specified subplot.

        Args:
            series (pd.Series): The timeseries data to be plotted in the specified subplot.
            subplot_index (int): A reference index to specify the subplot within the subplots list of the Plotter class
            object to be used for the plot.

        Returns:
            None: -

        Notes:
            - If a subplot is not specified by a subplot_index, the plot is added to the current subplot.
        """
        ax = self._get_subplot(subplot_index=subplot_index)
        ax.scatter(series.index, series, label=series.name)

    # PLOT FOR SERIES DATA
    def plot_line(
        self,
        series_x: pd.Series,
        series_y: pd.Series,
        subplot_index: Optional[int] = None,
    ) -> None:
        """Plots a line plot of a two series against each other in a specified subplot.

        Args:
            series_x (pd.Series): The series to be plotted on the x-axis in the specified subplot.
            series_y (pd.Series): The series to be plotted on the y-axis in the specified subplot.
            subplot_index (int): A reference index to specify the subplot within the subplots list of the Plotter class
            object to be used for the plot.

        Returns:
            None: -

        Notes:
            - If a subplot is not specified by a subplot_index, the plot is added to the current subplot.
        """
        ax = self._get_subplot(subplot_index=subplot_index)
        ax.plot(series_x, series_y, label=f"{series_x.name} vs {series_y.name}")

    # SCATTER PLOT FOR SERIES DATA
    def plot_scatter(
        self,
        series_x: pd.Series,
        series_y: pd.Series,
        subplot_index: Optional[int] = None,
    ) -> None:
        """Plots a scatter plot of a two series against each other in a specified subplot.

        Args:
            series_x (pd.Series): The series to be plotted on the x-axis in the specified subplot.
            series_y (pd.Series): The series to be plotted on the y-axis in the specified subplot.
            subplot_index (int): A reference index to specify the subplot within the subplots list of the Plotter class
            object to be used for the plot.

        Returns:
            None: -

        Notes:
            - If a subplot is not specified by a subplot_index, the plot is added to the current subplot.
        """
        ax = self._get_subplot(subplot_index=subplot_index)
        ax.scatter(series_x, series_y, label=f"{series_x.name} vs {series_y.name}")

    # STEM PLOT
    def plot_stems(
        self, series: pd.Series, subplot_index: Optional[int] = None
    ) -> None:
        """Plots a stem plot of a series in a specified subplot.

        Args:
            series (pd.Series): The series data to be plotted in the specified subplot.
            subplot_index (int): A reference index to specify the subplot within the subplots list of the Plotter class
            object to be used for the plot.

        Returns:
            None: -

        """
        ax = self._get_subplot(subplot_index=subplot_index)
        ax.stem(series.index, series, label=series.name, basefmt="k-")

    # FILL PLOT
    def plot_filler(
        self,
        series_low: pd.Series,
        series_up: pd.Series,
        subplot_index: Optional[int] = None,
    ) -> None:
        """Plots a filler of a series of value pairs in a specified subplot.

        Args:
            series_low (pd.Series): The series of values to be plotted as lower bounds in the specified subplot.
            series_up (pd.Series): The series of values to be plotted as upper bounds in the specified subplot.
            subplot_index: A reference index to specify the subplot within the subplots list of the Plotter class
            object to be used for the plot.

        Returns:
            None: -

        """
        ax = self._get_subplot(subplot_index=subplot_index)
        ax.fill_between(series_low.index, series_low, series_up, alpha=0.2)
