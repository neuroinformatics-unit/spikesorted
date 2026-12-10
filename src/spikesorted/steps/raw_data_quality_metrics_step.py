"""Raw-data quality metrics step for one session shank."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar

import spikeinterface as si
import spikeinterface.qualitycontrol as sqc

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
class RawDataQualityMetricsStep(BasePipelineStep):
    """Compute and save raw-data quality metrics for one session and shank.

    The ``run()`` method wraps SpikeInterface's ``raw_data_quality_metrics()``,
    which saves RMS summaries as CSVs and a quality plot. When the config
    includes ``bad_channel_detection``, the detected bad channels are removed
    from the recording first.

    Parameters
    ----------
    session_name
        Name of the session to process.

    shank_id
        ID of the shank to process.

    config_path
        Path to the YAML pipeline configuration file containing the
        ``raw_data_quality_metrics`` settings.

    output_path
        The subject folder. The input recording is read from the session
        shank's ``input_data`` folder, and outputs are written beside it.

    session_names
        All sessions contributing to the bad-channel union. Required when
        loading union bad channels with ``combine_sessions`` enabled.

    See Also
    --------
    spikeinterface.qualitycontrol.raw_data_quality_metrics

    Examples
    --------
    >>> RawDataQualityMetricsStep(
    ...     session_name="ses-001",
    ...     shank_id="0",
    ...     config_path="config.yaml",
    ...     output_path="/derivatives/sub-001",
    ... ).run()
    """

    session_names: tuple[str, ...] = ()

    _step_name: ClassVar[str] = "raw_data_quality_metrics"

    @classmethod
    def get_output_filepaths(
        cls, output_path: str | Path, session_name: str, shank_id: str
    ) -> list[Path]:
        """Return the quality plot and raw and preprocessed AP summary CSVs.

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
            The segment-zero PNG, raw AP CSV and preprocessed AP CSV.
            Input data requires single-segment recordings.
        """
        shank_path = get_step_output_folder_path(
            output_path, cls._step_name, session_name, shank_id
        )
        return [
            shank_path / "raw_data_quality_metrics_seg_0.png",
            shank_path / "raw_ap_recording.csv",
            shank_path / "preprocessed_ap_recording.csv",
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
            The session shank's ``recording.json`` and ``recording_info.yaml``,
            plus bad-channel inputs when ``bad_channel_detection`` is enabled:
            the shank's union CSV and session metadata with ``combine_sessions``,
            otherwise the session shank's bad-channel detection CSV.
        """
        input_paths = InputDataStep.get_output_filepaths(
            output_path, session_name, shank_id
        )

        input_paths.extend(
            get_bad_channel_input_paths(output_path, config, session_name, shank_id)
        )
        return input_paths

    def run(self, verbose: bool = True) -> None:
        """Remove bad channels and save SI's metric summaries and plots.

        Parameters
        ----------
        verbose
            Whether to print progress messages.
        """
        self.perform_checks()

        metrics_kwargs = self.config["raw_data_quality_metrics"]

        shank_path = self.get_output_filepaths(
            self.output_path, self.session_name, self.shank_id
        )[0].parent

        shank_id_message = f", shank {self.shank_id}" if self.shank_id else ""
        message_user(
            f"Running raw-data quality metrics for session {self.session_name}"
            + shank_id_message,
            verbose,
        )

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

        sqc.raw_data_quality_metrics(
            shank_recording, folder=shank_path, verbose=verbose, **metrics_kwargs
        )

        message_user(
            f"Raw-data quality metrics saved to: {shank_path}",
            verbose,
        )

    def needs_gpu(self) -> bool:
        """Report whether raw-data quality metrics require a GPU."""
        return False
