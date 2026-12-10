"""Artifact detection step for one session shank."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar

import pandas as pd
import spikeinterface as si
import spikeinterface.preprocessing as spre

from spikesorted.plotting.artifact_detection import save_artifact_report
from spikesorted.steps.bad_channel_detection.utils import (
    get_bad_channel_input_paths,
    remove_bad_channels,
)
from spikesorted.steps.base import BasePipelineStep
from spikesorted.steps.input_data_step import InputDataStep
from spikesorted.utils.output_paths import get_step_output_folder_path
from spikesorted.utils.utils import message_user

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

    ``artifact_detection_report.png``
        The total artifact count and traces around up to six detected periods,
        or a report stating that no artifacts were detected.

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
    def get_output_filepaths(
        cls, output_path: str | Path, session_name: str, shank_id: str
    ) -> list[Path]:
        """Return the artifact periods CSV and report PNG.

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
            The periods CSV followed by the report, both written even when
            no artifacts are detected.
        """
        shank_path = get_step_output_folder_path(
            output_path, cls._step_name, session_name, shank_id
        )
        return [
            shank_path / "event_periods.csv",
            shank_path / "artifact_detection_report.png",
        ]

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
            The session shank's recording JSON and metadata YAML, plus the
            detection CSV or union CSV and session metadata when enabled.
        """
        input_paths = InputDataStep.get_output_filepaths(
            output_path, session_name, shank_id
        )
        input_paths.extend(
            get_bad_channel_input_paths(output_path, config, session_name, shank_id)
        )
        return input_paths

    def run(self, verbose: bool = True) -> None:
        """Detect saturation periods and save sample indices and times in seconds.

        Parameters
        ----------
        verbose
            Whether to print progress messages.
        """
        self.perform_checks()

        saturation_kwargs = self.config["artifact_detection"]["saturation"]

        periods_path, report_path = self.get_output_filepaths(
            self.output_path, self.session_name, self.shank_id
        )
        shank_path = periods_path.parent
        shank_id_message = f", shank {self.shank_id}" if self.shank_id else ""
        message_user(
            f"Running artifact detection for session {self.session_name}"
            + shank_id_message,
            verbose,
        )

        shank_path.mkdir(parents=True, exist_ok=True)

        shank_recording = si.load(
            InputDataStep.get_output_filepaths(
                self.output_path, self.session_name, self.shank_id
            )[0]
        )

        shank_recording = remove_bad_channels(
            shank_recording,
            get_bad_channel_input_paths(
                self.output_path, self.config, self.session_name, self.shank_id
            ),
            self.session_names,
        )

        # Perform artefact detection and save the results to CSV
        periods = spre.detect_artifact_periods(
            shank_recording,
            method="saturation",
            method_kwargs=saturation_kwargs,
        )

        self._save_artefact_periods(
            periods_path, periods, shank_recording, "SATURATION"
        )

        save_artifact_report(shank_recording, periods, report_path)

        message_user(
            f"Artifact periods saved to: {periods_path}",
            verbose,
        )

    @staticmethod
    def _save_artefact_periods(periods_path, periods, recording, label):
        """Save sample periods with corresponding recording times and labels."""
        periods_df = pd.DataFrame(
            {
                "start_sample_index": periods["start_sample_index"],
                "end_sample_index": periods["end_sample_index"],
                "start_time": recording.sample_index_to_time(
                    periods["start_sample_index"]
                ),
                "stop_time": recording.sample_index_to_time(
                    periods["end_sample_index"]
                ),
                "label": label,
            }
        )
        periods_df.to_csv(periods_path, index=False)

    def needs_gpu(self) -> bool:
        """Report whether the configured detection method requires a GPU."""
        return False
