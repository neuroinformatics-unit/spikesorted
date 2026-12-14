"""Trace maps of detected bad channels."""

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import spikeinterface.core as sic
import spikeinterface.widgets as sw

TRACE_WINDOW_S = 5.0


def plot_bad_channels(
    recording: sic.BaseRecording, bad_channels: pd.DataFrame, plot_path: Path
) -> None:
    """Mark detected channels on a trace map centred on the recording midpoint.

    Parameters
    ----------
    recording
        The filtered session shank used for detection.
    bad_channels
        Detected channel IDs and their SpikeInterface labels.
    plot_path
        Destination for the PNG.
    """
    start_time = recording.get_start_time()
    end_time = recording.get_end_time()
    midpoint_time = (start_time + end_time) / 2

    time_range = (
        max(start_time, midpoint_time - TRACE_WINDOW_S / 2),
        min(end_time, midpoint_time + TRACE_WINDOW_S / 2),
    )

    widget = sw.plot_traces(
        recording,
        time_range=time_range,
        mode="map",
        order_channel_by_depth=True,
        backend="matplotlib",
        return_in_uV=recording.has_scaleable_traces(),
        figsize=(12, max(6, 0.25 * len(bad_channels) + 1)),
    )
    try:
        axis = widget.ax
        channel_ids = widget.data_plot["channel_ids"]
        num_channels = len(channel_ids)

        # Centre each channel ID on its row, including sites at equal depth.
        image = axis.images[0]
        image.set_extent((*image.get_extent()[:2], -0.5, num_channels - 0.5))

        labels = bad_channels.set_index("channel_id")["label"]
        bad_channel_rows = np.flatnonzero(np.isin(channel_ids, labels.index))

        label_spacing = num_channels / max(20, len(bad_channel_rows))
        label_rows = _get_label_rows(bad_channel_rows, num_channels, label_spacing)

        for bad_channel_row, label_row in zip(
            bad_channel_rows, label_rows, strict=True
        ):
            channel_id = channel_ids[bad_channel_row]

            axis.annotate(
                f"{channel_id}  ({labels.at[channel_id]})",
                xy=(0, bad_channel_row),
                xytext=(-0.08, label_row),
                xycoords=axis.get_yaxis_transform(),
                ha="right",
                va="center",
                color="red",
                arrowprops={"arrowstyle": "-|>", "color": "red", "lw": 1.5},
            )

        tick_rows = _get_tick_rows(
            num_channels, bad_channel_rows, label_rows, label_spacing
        )
        axis.set_yticks(tick_rows, labels=channel_ids[tick_rows])
        axis.set_xlabel("Time (s)")
        axis.set_title(f"Bad channels detected: {len(bad_channel_rows)}")

        widget.figure.savefig(plot_path, dpi=150, bbox_inches="tight")
    finally:
        plt.close(widget.figure)


def _get_label_rows(
    bad_channel_rows: np.ndarray, num_channels: int, label_spacing: float
) -> list[float]:
    """Return where to write each bad channel's label, without overlaps.

    A label is written beside its channel's row when there is room.
    Labels of neighbouring channels are moved apart, staying within the
    plot, and each keeps an arrow pointing to its channel.

    Parameters
    ----------
    bad_channel_rows
        The plot row of each bad channel, in increasing order.
    num_channels
        The number of rows in the plot.
    label_spacing
        The smallest distance between two labels, in rows.

    Returns
    -------
    label_rows
        The vertical position of each label, in rows.
    """
    num_labels = len(bad_channel_rows)

    label_rows: list[float] = []
    for label_idx, bad_channel_row in enumerate(bad_channel_rows):
        if len(label_rows) == 0:
            lowest_row = 0.0
        else:
            lowest_row = label_rows[-1] + label_spacing

        # Leave room above for the labels still to be placed.
        num_labels_above = num_labels - label_idx - 1
        highest_row = num_channels - 1 - num_labels_above * label_spacing

        label_row = min(max(float(bad_channel_row), lowest_row), highest_row)
        label_rows.append(label_row)

    return label_rows


def _get_tick_rows(
    num_channels: int,
    bad_channel_rows: np.ndarray,
    label_rows: list[float],
    label_spacing: float,
) -> list[int]:
    """Return the rows to show a channel ID tick on.

    Up to eight evenly spaced rows are used. Rows of bad channels are left
    out, as are rows a bad channel's label would overlap.

    Parameters
    ----------
    num_channels
        The number of rows in the plot.
    bad_channel_rows
        The plot row of each bad channel.
    label_rows
        The vertical position of each bad channel's label, in rows.
    label_spacing
        The smallest distance between a tick and a label, in rows.

    Returns
    -------
    tick_rows
        The rows to label with their channel ID.
    """
    tick_rows = []
    for row in np.linspace(0, num_channels - 1, min(8, num_channels), dtype=int):
        if row in bad_channel_rows:
            continue

        if all(abs(row - label_row) >= label_spacing for label_row in label_rows):
            tick_rows.append(row)

    return tick_rows
