"""Load and validate artifact detection periods."""

import numpy as np
import pandas as pd
import spikeinterface.core.base as si_base

from spikesorted.utils.utils import message_user


def load_and_check_artefact_periods(
    periods_path, recording, verbose=False
) -> np.ndarray:
    """Validate saved artefact times and return SpikeInterface sample periods."""
    if not periods_path.is_file():
        raise FileNotFoundError(f"Artefact CSV not found: {periods_path}")

    message_user(
        f"Loading artefact periods from: {periods_path}",
        verbose,
    )

    # Check the stored samples (which we use) match the
    # stored times for this recording. Used as a confidence
    # check that everything is set up correctly.
    periods = pd.read_csv(periods_path)
    if not periods.empty:
        for sample_column, time_column in (
            ("start_sample_index", "start_time"),
            ("end_sample_index", "stop_time"),
        ):
            times = recording.sample_index_to_time(periods[sample_column].to_numpy())

            if not np.allclose(times, periods[time_column], rtol=0, atol=1e-8):
                raise ValueError(
                    f"Artefact {sample_column} does not match "
                    f"{time_column}: {periods_path}"
                )

    si_periods = np.zeros(len(periods), dtype=si_base.base_period_dtype)
    for column in ("start_sample_index", "end_sample_index"):
        si_periods[column] = periods[column].to_numpy()

    return si_periods
