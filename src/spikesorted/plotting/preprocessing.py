"""Plots of raw and preprocessed recording data."""

import matplotlib.pyplot as plt
import numpy as np
import spikeinterface.widgets as sw


def plot_preprocessing(recording, processed, plots_path):
    """Plot raw and preprocessed windows in probe depth order."""
    assert not plots_path.exists()

    plots_path.mkdir(parents=False, exist_ok=True)

    start = recording.get_start_time()
    duration = recording.get_duration()

    all_windows = [min(1.0, duration), min(0.1, duration)]

    for window in all_windows:
        middle_start = start + (duration - window) / 2

        time_ranges = {
            "start": (start, start + window),
            "middle": (middle_start, middle_start + window),
            "end": (start + duration - window, start + duration),
        }

        plot_number = 0
        for name, time_range in time_ranges.items():
            for label, current in (("raw", recording), ("prepro", processed)):
                plot_number += 1

                widget = sw.plot_traces(
                    current,
                    time_range=time_range,
                    mode="map",
                    order_channel_by_depth=True,
                    backend="matplotlib",
                    return_in_uV=recording.has_scaleable_traces(),
                )
                try:
                    channel_ids = widget.data_plot["channel_ids"]
                    count = len(channel_ids)
                    ticks = np.linspace(0, count - 1, min(8, count), dtype=int)

                    # Centre each channel ID on its row, including sites at equal depth.
                    image = widget.ax.images[0]
                    image.set_extent((*image.get_extent()[:2], -0.5, count - 0.5))
                    widget.ax.set_yticks(ticks, labels=channel_ids[ticks])
                    widget.ax.set_ylabel("Channel ID")

                    # seconds for > 1 and ms for < 1
                    time_label = (
                        f"{window:g}s" if window >= 1 else f"{window * 1000:g}ms"
                    )
                    widget.figure.suptitle(label)
                    widget.figure.tight_layout()
                    widget.figure.savefig(
                        plots_path
                        / f"{time_label}_{plot_number:02d}_{name}_{label}.png"
                    )
                finally:
                    plt.close(widget.figure)
