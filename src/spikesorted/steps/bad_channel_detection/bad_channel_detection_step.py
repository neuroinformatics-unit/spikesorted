"""Bad-channel detection step for one session shank."""

from __future__ import annotations

import dataclasses
import pathlib
import typing
import warnings

import pandas as pd

# Preload SciPy signal so its one-time import allocations are process baseline,
# rather than part of the first bad-channel detection chunk.
import scipy.signal  # noqa: F401
import spikeinterface as si
import spikeinterface.preprocessing as spre
from spikeinterface.preprocessing.common_reference import CommonReferenceRecording

from spikesorted.plotting import bad_channel_detection as bad_channel_plots
from spikesorted.steps import base, input_data_step
from spikesorted.utils import output_paths, utils


@dataclasses.dataclass(frozen=True)
class BadChannelDetectionStep(base.BasePipelineStep):
    """Detect bad channels for one session and shank.

    The ``run()`` method wraps SpikeInterface's ``detect_bad_channels()``.

    Parameters
    ----------
    session_name
        Name of the session to process.

    shank_id
        ID of the shank to process.

    config_path
        Path to the YAML pipeline configuration file containing the
        ``bad_channel_detection`` settings.

    output_path
        The subject folder. The input recording is read from the session
        shank's ``input_data`` folder, and outputs are written beside it.

    See Also
    --------
    spikeinterface.preprocessing.detect_bad_channels

    Notes
    -----
    The following files are saved for the session shank:

    ``bad_channels.csv``
        One row per detected bad channel, with columns ``channel_id``,
        ``label`` and ``channel_id_dtype``.

    ``all_channels.csv``
        One row per recording channel, including good channels, with the
        same columns. Labels are supplied by SpikeInterface's
        ``detect_bad_channels()``.

    ``bad_channels.png``
        The middle five seconds of the filtered recording, with each bad
        channel marked by its ID and label.

    Both CSVs list channels in recording order, include column headers and
    omit the DataFrame index.

    Examples
    --------
    >>> BadChannelDetectionStep(
    ...     session_name="ses-001",
    ...     shank_id="0",
    ...     config_path="config.yaml",
    ...     output_path="/derivatives/sub-001",
    ... ).run()
    """

    _step_name: typing.ClassVar[str] = "bad_channel_detection"

    @classmethod
    def get_output_filepaths(
        cls, output_path: str | pathlib.Path, session_name: str, shank_id: str
    ) -> list[pathlib.Path]:
        """Return the bad-channel detection files for a session shank.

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
            The bad channels CSV, the CSV for all channels and the traces plot.
        """
        shank_path = output_paths.get_step_output_folder_path(
            output_path, cls._step_name, session_name, shank_id
        )
        return [
            shank_path / "bad_channels.csv",
            shank_path / "all_channels.csv",
            shank_path / "bad_channels.png",
        ]

    @classmethod
    def get_input_paths(
        cls, output_path: str | pathlib.Path, session_name: str, shank_id: str
    ) -> list[pathlib.Path]:
        """Return the input data files this step reads for a session shank.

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
        input_paths
            The session shank's ``recording.json`` and ``recording_info.yaml``.
        """
        return input_data_step.InputDataStep.get_output_filepaths(
            output_path, session_name, shank_id
        )

    def run(self, verbose: bool = True) -> None:
        """Check inputs, high-pass at 300 Hz, and run IBL bad-channel detection.

        Save channel IDs and labels.

        Parameters
        ----------
        verbose
            Whether to print progress messages.
        """
        self.perform_checks()

        detection_kwargs = self.config["bad_channel_detection"]

        bad_channels_path, all_channels_path, plot_path = self.get_output_filepaths(
            self.output_path, self.session_name, self.shank_id
        )

        shank_id_message = f", shank {self.shank_id}" if self.shank_id else ""
        utils.message_user(
            f"Running bad channel detection for session {self.session_name}"
            + shank_id_message,
            verbose,
        )

        shank_path = bad_channels_path.parent
        shank_path.mkdir(parents=True, exist_ok=True)

        # Load, filter and run bad channel detection
        shank_recording = si.load(
            input_data_step.InputDataStep.get_output_filepaths(
                self.output_path, self.session_name, self.shank_id
            )[0]
        )

        filtered_recording = spre.highpass_filter(
            shank_recording, freq_min=self._highpass_freq_min
        )

        bad_channel_ids, channel_labels = spre.detect_bad_channels(
            filtered_recording, **detection_kwargs
        )

        channel_ids = shank_recording.get_channel_ids()
        all_channels = pd.DataFrame(
            {
                "channel_id": channel_ids,
                "label": channel_labels,
                "channel_id_dtype": channel_ids.dtype.str,
            }
        )
        bad_channels = all_channels[all_channels["channel_id"].isin(bad_channel_ids)]

        all_channels.to_csv(all_channels_path, index=False)
        bad_channels.to_csv(bad_channels_path, index=False)
        bad_channel_plots.plot_bad_channels(filtered_recording, bad_channels, plot_path)

        utils.message_user(f"Channel classifications saved to {shank_path}", verbose)

    def perform_checks(self) -> None:
        """Check the bad-channel detection input:

        - checks the input data files exist
        - warns when common referencing is found in the input's parent chain
        - throw a warning for low-count channels
        """
        super().perform_checks()

        # Fallback check on input data
        for input_path in self.get_input_paths(
            self.output_path, self.session_name, self.shank_id
        ):
            if not input_path.is_file():
                raise FileNotFoundError(
                    f"Input data file not found: {input_path}. "
                    "Run the input data step for this session first."
                )

        detection_method = self.config["bad_channel_detection"]["method"]

        recording = si.load(
            input_data_step.InputDataStep.get_output_filepaths(
                self.output_path, self.session_name, self.shank_id
            )[0]
        )

        # Check data has not been preprocessed already
        parent_recording = recording
        while parent_recording is not None:
            if isinstance(parent_recording, CommonReferenceRecording):
                warnings.warn(
                    f"Recording for session {self.session_name}, shank "
                    f"{self.shank_id} has already been referenced. "
                    "Bad-channel detection should run before common referencing.",
                    UserWarning,
                    stacklevel=2,
                )
                break

            parent_recording = parent_recording.get_parent()

        # Check this step is appropriate for the channel count
        num_channels = recording.get_num_channels()
        if detection_method == "coherence+psd" and num_channels <= 64:
            warnings.warn(
                f"Recording for session {self.session_name}, shank "
                f"{self.shank_id} has {num_channels} channels "
                "(64 or fewer). IBL bad-channel detection was developed for "
                "Neuropixels probes; review its suitability and thresholds "
                "for low-channel-count recordings.",
                UserWarning,
                stacklevel=2,
            )
