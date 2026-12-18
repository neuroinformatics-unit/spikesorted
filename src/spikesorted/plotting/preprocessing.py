"""Plots of raw and preprocessed recording data."""

import matplotlib.pyplot as plt
import spikeinterface.widgets as sw


def plot_preprocessing(recording, processed, plots_path):
    """Plot one-second start, middle and end windows before and after preprocessing."""
    assert not plots_path.exists()

    plots_path.mkdir(parents=False, exist_ok=True)

    start = recording.get_start_time()
    end = recording.get_end_time()
    duration = recording.get_duration()

    all_windows = [min(1.0, duration), min(0.1, duration)]

    for window in all_windows:
        middle_start = start + (duration - window) / 2

        time_ranges = {
            "start": (start, min(start + window, end)),
            "middle": (middle_start, min(middle_start + window, end)),
            "end": (max(start, end - window), end),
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
                    # seconds for > 1 and ms for < 1
                    time_label = (
                        f"{window:g}s" if window >= 1 else f"{window * 1000:g}ms"
                    )
                    widget.figure.suptitle(label)
                    widget.figure.savefig(
                        plots_path
                        / f"{time_label}_{plot_number:02d}_{name}_{label}.png"
                    )
                finally:
                    plt.close(widget.figure)
