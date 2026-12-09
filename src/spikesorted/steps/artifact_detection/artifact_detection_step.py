"""Artifact detection step for one session shank."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar

import spikeinterface as si
import spikeinterface.preprocessing as spre

from spikesorted.plotting.artifact_detection import save_artifact_plots
from spikesorted.steps.bad_channel_detection.bad_channel_detection_step import (
    BadChannelDetectionStep,
)
from spikesorted.steps.bad_channel_detection.utils import (
    load_bad_channel_ids,
    load_bad_channel_union_ids,
)
from spikesorted.steps.bad_channel_union_step import (
    BadChannelUnionStep,
)
from spikesorted.steps.base import BasePipelineStep
from spikesorted.steps.input_data_step import InputDataStep
from spikesorted.utils.utils import message_user

from .utils import get_artifact_periods_filepath, save_artefact_periods

if TYPE_CHECKING:
    from spikesorted.validation.config_validation import Config


@dataclass(frozen=True)
class ArtifactDetectionStep(BasePipelineStep):
    """Detect artifact periods for one session and shank.

    The ``run()`` method wraps SpikeInterface's ``detect_artifact_periods()``
    with the ``saturation`` method. When the config includes
    ``bad_channel_detection``, the detected bad channels are removed from the
    recording first.

    Parameters
    ----------
    session_name
        Name of the session to process.

    shank_id
        ID of the shank to process.

    config_path
        Path to the YAML pipeline configuration file containing the
        ``artifact_detection`` settings.

    output_path
        The subject folder. The input recording is read from the session
        shank's ``input_data`` folder, and outputs are written beside it.

    session_names
        All sessions contributing to the bad-channel union. Required when
        loading union bad channels with ``combine_sessions`` enabled.

    See Also
    --------
    spikeinterface.preprocessing.detect_artifact_periods

    Notes
    -----
    The following files are saved for the session shank:

    ``event_periods.csv``
        One row per detected artifact period, with its start and end as
        sample indices and as times in seconds, and a label.

    ``artifact_detection_plots/artifact_periods.png``
        Traces around up to six of the detected periods. Only saved when
        artifacts are found.

    Examples
    --------
    >>> ArtifactDetectionStep(
    ...     session_name="ses-001",
    ...     shank_id="0",
    ...     config_path="config.yaml",
    ...     output_path="/derivatives/sub-001",
    ... ).run()
    """

    session_names: tuple[str, ...] = ()

    _step_name: ClassVar[str] = "artifact_detection"

    @classmethod
    def get_input_paths(
        cls,
        output_path: str | Path,
        config: Config,
        session_name: str,
        shank_id: str,
    ) -> list[Path]:
        """Return the paths this step waits for, for a session shank.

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
            The CSV holding the bad channels to remove when the config
            includes ``bad_channel_detection``: the shank's union CSV and session
            metadata with ``combine_sessions``, otherwise the session shank's
            bad-channel detection CSV. Without ``bad_channel_detection``, the session
            shank's ``recording.json`` and ``recording_info.yaml``.
        """
        if "bad_channel_detection" in config:
            if "combine_sessions" in config:
                return BadChannelUnionStep.get_output_filepaths(output_path, shank_id)
            else:
                return [
                    BadChannelDetectionStep.get_output_filepaths(
                        output_path, session_name, shank_id
                    )[0]
                ]
        else:
            return InputDataStep.get_output_filepaths(
                output_path, session_name, shank_id
            )

    def run(self, verbose: bool = True) -> None:
        """Detect saturation periods and save sample indices and times in seconds.

        Parameters
        ----------
        verbose
            Whether to print progress messages.
        """
        self.perform_checks()

        saturation_kwargs = self.config["artifact_detection"].get("saturation")

        shank_path = self.get_output_filepaths(
            self.output_path, self.session_name, self.shank_id
        )[0]
        shank_id_message = f", shank {self.shank_id}" if self.shank_id else ""
        message_user(
            f"Running artifact detection for session {self.session_name}"
            + shank_id_message,
            verbose,
        )

        periods_path = get_artifact_periods_filepath(shank_path)
        shank_path.mkdir(parents=True, exist_ok=True)

        shank_recording = si.load(
            InputDataStep.get_output_filepaths(
                self.output_path, self.session_name, self.shank_id
            )[0]
        )

        # Remove bad channels if they exist
        # TODO: to be moved to check_requirements()
        if "bad_channel_detection" in self.config:
            if "combine_sessions" in self.config:
                channel_ids_path, sessions_path = (
                    BadChannelUnionStep.get_output_filepaths(
                        self.output_path, self.shank_id
                    )
                )
                bad_channel_ids = load_bad_channel_union_ids(
                    channel_ids_path, sessions_path, self.session_names
                )
            else:
                channel_ids_path = BadChannelDetectionStep.get_output_filepaths(
                    self.output_path, self.session_name, self.shank_id
                )[0]
                bad_channel_ids = load_bad_channel_ids(channel_ids_path)
            if len(bad_channel_ids) != 0:
                shank_recording = shank_recording.remove_channels(bad_channel_ids)

        # Perform artefact detection and save the results to CSV
        periods = spre.detect_artifact_periods(
            shank_recording,
            method="saturation",
            method_kwargs=saturation_kwargs,
        )

        save_artefact_periods(shank_path, periods, shank_recording, "SATURATION")

        # Create a plot of a few artefacts and save this to disk.
        save_artifact_plots(shank_recording, periods, shank_path)

        message_user(
            f"Artifact periods saved to: {periods_path}",
            verbose,
        )

    def perform_checks(self) -> None:
        """Check the artifact detection settings:

        - checks the ``saturation`` option is passed
        - checks the unsupported ``envelope`` option is not passed
        """
        super().perform_checks()

        all_kwargs = self.config["artifact_detection"]
        saturation_kwargs = all_kwargs.get("saturation")
        if saturation_kwargs is None:
            raise ValueError("Must pass `saturation` option for artifact detection.")

        envelope_kwargs = all_kwargs.get("envelope")
        if envelope_kwargs:
            raise NotImplementedError(
                "`envelope` option for artifact detection is not currently supported."
            )

    def needs_gpu(self) -> bool:
        """Report whether the configured detection method requires a GPU."""
        return False
