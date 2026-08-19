"""Visualisation stage: three charts built from the stored observations.

Every function takes a pandas dataframe as a parameter, as the assignment
requires. The caller is responsible for producing that dataframe from the
database - none of these functions know where the data came from.
"""

import os

import matplotlib

# "Agg" draws straight to a file and needs no window system. The customer runs
# this on a Linux server that may have no screen at all, so this must not
# depend on a graphical desktop being available.
matplotlib.use("Agg")

import matplotlib.pyplot as plt

MEASUREMENTS = ["sepal_length", "sepal_width", "petal_length", "petal_width"]


def save_figure(figure, output_dir, name):
    """Save a chart to disk and close it again."""
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)

    target = os.path.join(output_dir, name)
    figure.savefig(target, dpi=150, bbox_inches="tight")

    # Closing matters: matplotlib keeps every open figure in memory.
    plt.close(figure)

    return target


def scatter_plot(frame, output_dir):
    """Sepal length against petal length.

    A scatter plot is right here because both values are measurements on a
    scale, and the question is whether they grow together.
    """
    figure, axes = plt.subplots(figsize=(8, 6))

    axes.scatter(
        frame["sepal_length"],
        frame["petal_length"],
        s=60,
        alpha=0.75,
        edgecolor="black",
        linewidth=0.5,
    )

    axes.set_xlabel("Sepal length (cm)")
    axes.set_ylabel("Petal length (cm)")
    axes.set_title("Iris-setosa: sepal length against petal length")
    axes.grid(True, linestyle=":", alpha=0.5)

    return save_figure(figure, output_dir, "scatter_sepal_vs_petal_length.png")


def histogram(frame, output_dir, bins=10):
    """How petal width is distributed.

    A histogram answers a different question than the scatter plot: not how
    two measurements relate, but how one is spread across the population.
    """
    figure, axes = plt.subplots(figsize=(8, 6))

    axes.hist(frame["petal_width"], bins=bins, edgecolor="black", linewidth=0.8)

    axes.set_xlabel("Petal width (cm)")
    axes.set_ylabel("Number of observations")
    axes.set_title("Iris-setosa: distribution of petal width (" + str(bins) + " bins)")
    axes.grid(True, axis="y", linestyle=":", alpha=0.5)

    return save_figure(figure, output_dir, "histogram_petal_width.png")


def boxplots(frame, output_dir):
    """All four measurements as boxplots in a 2x2 grid.

    Each measurement gets its own little chart rather than sharing one, since
    the four are on different scales - a shared axis would squash petal width
    down to a flat line.
    """
    figure, axes_grid = plt.subplots(2, 2, figsize=(10, 8))

    # Walk through the 2x2 grid position by position, so it is obvious which
    # measurement ends up where.
    positions = [(0, 0), (0, 1), (1, 0), (1, 1)]

    for i in range(len(MEASUREMENTS)):
        column = MEASUREMENTS[i]
        row_number, column_number = positions[i]
        axes = axes_grid[row_number][column_number]

        axes.boxplot(frame[column].dropna(), tick_labels=[column])
        axes.set_ylabel("cm")
        axes.set_title(column.replace("_", " ").capitalize())
        axes.grid(True, axis="y", linestyle=":", alpha=0.5)

    figure.suptitle("Iris-setosa: spread of the four measurements", fontsize=14)
    figure.tight_layout()

    return save_figure(figure, output_dir, "boxplots_all_measurements.png")
