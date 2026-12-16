"""Input data step: describe one session shank's recording on disk."""

from __future__ import annotations

import dataclasses
import hashlib
import pathlib
import typing

import numpy as np
import spikeinterface.core as sic
import yaml

from spikesorted.steps import input_data_validation
from spikesorted.utils import load_recording as recording_io
from spikesorted.utils import output_paths

if typing.TYPE_CHECKING:
    from spikesorted.validation import config_validation


@dataclasses.dataclass(frozen=True)
class InputDataStep:
    """Prepare one session shank's recording for the pipeline's later steps.

    Writes a ``recording.json`` that later steps load and a ``recording_info.yaml``
    describing where the recording came from. Raw data is never copied:
    ``recording.json`` points at the original files. Use ``get_shank_ids()``
    to find which shanks a session's recording has.

    Parameters
    ----------
    recording_path
        Session recording in a format supported by ``recording_io.load_recording``.
    session_name
        Name of the session, used for its output folder.
    shank_id
        Shank to prepare.
    output_path
        The subject folder that all outputs are written below.
    stream_name
        Recording stream name, or None to select the AP stream automatically.
    probe_path
        A probeinterface ``.json`` or ``.prb`` file to attach to the
        recording, or None to keep the probe the recording was loaded with.

    Examples
    --------
    >>> for shank_id in InputDataStep.get_shank_ids("/data/ses-001/recording"):
    ...     InputDataStep(
    ...         recording_path="/data/ses-001/recording",
    ...         session_name="ses-001",
    ...         shank_id=shank_id,
    ...         output_path="/derivatives/sub-001",
    ...     ).run()
    """

    recording_path: str | pathlib.Path
    session_name: str
    shank_id: str
    output_path: str | pathlib.Path
    stream_name: str | None = None
    probe_path: str | pathlib.Path | None = None

    _step_name: typing.ClassVar[str] = "input_data"

    @staticmethod
    def validate_inputs(
        recording_paths: dict[str, str | pathlib.Path],
        pipeline_config: config_validation.Config,
        last_step_name: str | None,
        stream_name: str | None = None,
        probe_path: str | pathlib.Path | None = None,
    ) -> None:
        """Check all sessions before workflow cleanup or jobs start.

        Parameters
        ----------
        recording_paths
            Recording paths keyed by session name.
        pipeline_config
            The validated pipeline configuration.
        last_step_name
            Latest requested step, or None for the complete workflow.
        stream_name
            Recording stream name, or None to select the AP stream automatically.
        probe_path
            A probe file to attach to the recordings, or None.
        """
        if "combine_sessions" in pipeline_config and len(recording_paths) < 2:
            raise ValueError(
                "combine_sessions requires at least two sessions, but only one was "
                "provided. Remove combine_sessions from the config to run a single "
                "session."
            )

        for session_name in sorted(recording_paths):
            recording = recording_io.load_recording(
                recording_paths[session_name],
                stream_name=stream_name,
                probe_path=probe_path,
            )
            input_data_validation.check_recording_requirements(
                recording, session_name, pipeline_config, last_step_name
            )

    @classmethod
    def get_output_filepaths(
        cls, output_path: str | pathlib.Path, session_name: str, shank_id: str
    ) -> list[pathlib.Path]:
        """Return the input data files for a session shank.

        Parameters
        ----------
        output_path
            The subject folder.
        session_name
            Name of the session.
        shank_id
            Shank ID.

        Returns
        -------
        output_filepaths
            The recording JSON followed by the recording information YAML.
        """
        input_data_path = output_paths.get_step_output_folder_path(
            output_path, cls._step_name, session_name, shank_id
        )
        return [
            input_data_path / "recording.json",
            input_data_path / "recording_info.yaml",
        ]

    def run(self) -> None:
        """Write the session shank's ``recording.json`` and ``recording_info.yaml``."""
        recording = recording_io.load_recording(
            self.recording_path,
            stream_name=self.stream_name,
            probe_path=self.probe_path,
        )

        input_data_validation.check_num_segments(recording, self.session_name)

        shank_recording = _split_by_shank(recording)[self.shank_id]

        recording_json_path, recording_info_path = self.get_output_filepaths(
            self.output_path, self.session_name, self.shank_id
        )
        recording_json_path.parent.mkdir(parents=True, exist_ok=True)

        shank_recording.dump_to_json(recording_json_path, include_properties=True)

        with recording_info_path.open("w", encoding="utf-8") as file:
            yaml.safe_dump(
                self._get_recording_info(shank_recording), file, sort_keys=False
            )

    def _get_recording_info(self, recording: sic.BaseRecording) -> dict:
        """Describe a shank recording and where it was loaded from.

        Parameters
        ----------
        recording
            The shank's recording.

        Returns
        -------
        recording_info
            The contents of ``recording_info.yaml``.
        """
        channel_ids = recording.get_channel_ids()
        return {
            "session": self.session_name,
            "shank": self.shank_id,
            "recording_path": str(self.recording_path),
            "sampling_frequency": float(recording.get_sampling_frequency()),
            "num_samples": int(recording.get_num_samples()),
            "channel_ids": [str(channel_id) for channel_id in channel_ids],
            "channel_id_dtype": channel_ids.dtype.str,
            "fingerprint": _get_fingerprint(recording),
        }

    @classmethod
    def get_shank_ids(
        cls,
        recording_path: str | pathlib.Path,
        stream_name: str | None = None,
        probe_path: str | pathlib.Path | None = None,
    ) -> list[str]:
        """Return the shank IDs of a session's recording.

        Parameters
        ----------
        recording_path
            Path to the session's recording.
        stream_name
            Recording stream name, or None to select the AP stream automatically.
        probe_path
            A probe file to attach to the recording, or None.

        Returns
        -------
        shank_ids
            One ID per ``group``, or ``["0"]`` for a recording without groups.
        """
        recording = recording_io.load_recording(
            recording_path, stream_name=stream_name, probe_path=probe_path
        )

        return list(_split_by_shank(recording))


def _split_by_shank(recording: sic.BaseRecording) -> dict[str, sic.BaseRecording]:
    """Split a recording by its ``group`` property.

    Parameters
    ----------
    recording
        The session's full recording.

    Returns
    -------
    shank_recordings
        Recordings by shank ID. A single-group recording is kept whole under
        its group's ID.
    """
    channel_groups = recording.get_property("group")
    if channel_groups is None:
        # A recording without a probe has no groups, so it is one shank.
        return {"0": recording}

    unique_groups = np.unique(channel_groups)
    if len(unique_groups) == 1:
        return {str(unique_groups[0]): recording}
    else:
        shank_recordings = {}
        for group, shank_recording in recording.split_by("group").items():
            shank_recordings[str(group)] = shank_recording
        return shank_recordings


def _get_fingerprint(recording: sic.BaseRecording) -> str:
    """Hash one second of samples from 10% into a recording.

    Parameters
    ----------
    recording
        The recording to fingerprint.

    Returns
    -------
    fingerprint
        The SHA-256 hex digest of the samples.
    """
    num_samples = recording.get_num_samples()
    start_frame = num_samples // 10
    end_frame = min(start_frame + int(recording.get_sampling_frequency()), num_samples)
    traces = recording.get_traces(start_frame=start_frame, end_frame=end_frame)
    return hashlib.sha256(np.ascontiguousarray(traces).tobytes()).hexdigest()
