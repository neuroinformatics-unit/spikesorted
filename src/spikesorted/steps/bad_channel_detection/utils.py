"""Select, load and remove detected bad channels."""

from __future__ import annotations

import pathlib
import typing

import numpy as np
import pandas as pd
import spikeinterface.core as sic
import yaml

if typing.TYPE_CHECKING:
    from spikesorted.validation import config_validation


def get_bad_channel_input_paths(
    output_path: str | pathlib.Path,
    config: config_validation.Config,
    session_name: str,
    shank_id: str,
) -> list[pathlib.Path]:
    """Select the enabled detection CSV or union CSV and session metadata.

    Parameters
    ----------
    output_path
        The subject folder.
    config
        The loaded pipeline config.
    session_name
        Name of the session.
    shank_id
        Shank ID.

    Returns
    -------
    input_paths
        Bad-channel input files, or an empty list when detection is disabled.
    """
    from spikesorted.steps import bad_channel_union_step
    from spikesorted.steps.bad_channel_detection import bad_channel_detection_step

    if "bad_channel_detection" not in config:
        return []
    if "combine_sessions" in config:
        return bad_channel_union_step.BadChannelUnionStep.get_output_filepaths(
            output_path, shank_id
        )
    else:
        return [
            bad_channel_detection_step.BadChannelDetectionStep.get_output_filepaths(
                output_path, session_name, shank_id
            )[0]
        ]


def remove_bad_channels(
    recording: sic.BaseRecording,
    bad_channel_paths: list[pathlib.Path],
    session_names: tuple[str, ...],
) -> sic.BaseRecording:
    """Load detected bad channels and remove them from a recording.

    Parameters
    ----------
    recording
        The recording to process.
    bad_channel_paths
        Files returned by ``get_bad_channel_input_paths()``.
    session_names
        Expected contributing sessions when loading a union.

    Returns
    -------
    recording
        The recording without detected bad channels, or the original recording
        when detection is disabled or no bad channels were found.
    """
    if not bad_channel_paths:
        return recording

    if len(bad_channel_paths) == 2:
        bad_channel_ids = load_bad_channel_union_ids(
            bad_channel_paths[0], bad_channel_paths[1], session_names
        )
    else:
        bad_channel_ids = load_bad_channel_ids(bad_channel_paths[0])

    if len(bad_channel_ids) != 0:
        return recording.remove_channels(bad_channel_ids)
    return recording


def load_bad_channel_ids(channel_ids_path: str | pathlib.Path) -> np.ndarray:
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
    bad_channels = pd.read_csv(
        channel_ids_path, dtype={"channel_id": str}, keep_default_na=False
    )

    bad_channel_ids = bad_channels["channel_id"].to_numpy()

    if not bad_channels.empty:
        # Bad channels can be str or int dtype
        bad_channels_type = bad_channels["channel_id_dtype"].iloc[0]
        bad_channel_ids = bad_channel_ids.astype(bad_channels_type)

    return bad_channel_ids


def load_bad_channel_union_ids(
    channel_ids_path: str | pathlib.Path,
    sessions_path: str | pathlib.Path,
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
    with pathlib.Path(sessions_path).open(encoding="utf-8") as file:
        union_sessions = yaml.safe_load(file)["sessions"]

    if sorted(union_sessions) != sorted(expected_session_names):
        raise ValueError(
            f"Bad-channel union sessions {union_sessions} do not match "
            f"the requested sessions {list(expected_session_names)}."
        )

    return load_bad_channel_ids(channel_ids_path)
