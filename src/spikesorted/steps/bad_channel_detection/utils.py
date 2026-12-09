"""Load and save bad-channel IDs, labels and union metadata."""

from pathlib import Path

import numpy as np
import pandas as pd
import yaml


def load_bad_channel_ids(channel_ids_path: str | Path) -> np.ndarray:
    """Read bad-channel IDs from CSV and restore their original dtype.

    Parameters
    ----------
    channel_ids_path
        The bad-channel IDs CSV.

    Returns
    -------
    bad_channel_ids
        The channel IDs in their original dtype.
    """
    bad_channels = pd.read_csv(channel_ids_path, dtype={"channel_id": str})

    bad_channel_ids = bad_channels["channel_id"].to_numpy()

    if not bad_channels.empty:
        # Bad channels can be str or int dtype
        bad_channels_type = bad_channels["channel_id_dtype"].iloc[0]
        bad_channel_ids = bad_channel_ids.astype(bad_channels_type)

    return bad_channel_ids


def load_bad_channel_union_ids(
    channel_ids_path: str | Path,
    sessions_path: str | Path,
    expected_session_names: tuple[str, ...],
) -> np.ndarray:
    """Check the union's contributing sessions and load its bad-channel IDs.

    Parameters
    ----------
    channel_ids_path
        The union bad-channel IDs CSV.
    sessions_path
        The union session metadata YAML.
    expected_session_names
        The sessions expected to contribute to the union.

    Returns
    -------
    bad_channel_ids
        The union channel IDs in their original dtype.
    """
    with Path(sessions_path).open(encoding="utf-8") as file:
        union_sessions = yaml.safe_load(file)["sessions"]

    if sorted(union_sessions) != sorted(expected_session_names):
        raise ValueError(
            f"Bad-channel union sessions {union_sessions} do not match "
            f"the requested sessions {list(expected_session_names)}."
        )

    return load_bad_channel_ids(channel_ids_path)


def save_bad_channel_ids(shank_path, bad_channel_ids, channel_id_dtype):
    """Save IDs with a shared dtype or a dtype per ID for a session union."""
    bad_ids_df = pd.DataFrame(
        {
            "channel_id": bad_channel_ids,
            "channel_id_dtype": channel_id_dtype,
        }
    )
    bad_ids_df.to_csv((shank_path / "bad_channel_ids.csv"), index=False)


def save_bad_channel_labels(shank_path, channel_ids, channel_labels, channel_id_dtype):
    """Save all channel IDs, their labels and original dtype."""
    labels_df = pd.DataFrame(
        {
            "channel_id": channel_ids,
            "label": channel_labels,
            "channel_id_dtype": channel_id_dtype,
        }
    )
    labels_df.to_csv((shank_path / "bad_channel_labels.csv"), index=False)
