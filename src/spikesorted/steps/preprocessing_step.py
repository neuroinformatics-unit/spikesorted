"""Preprocess one session shank using SpikeInterface's ordered pipeline."""

from __future__ import annotations

import copy
import dataclasses
import pathlib
import typing

import spikeinterface as si
import spikeinterface.preprocessing as spre

from spikesorted.plotting import preprocessing as preprocessing_plots
from spikesorted.steps import bad_channel_union_step, base, input_data_step
from spikesorted.steps.artifact_detection import artifact_detection_step
from spikesorted.steps.artifact_detection import utils as artifact_utils
from spikesorted.steps.bad_channel_detection import (
    bad_channel_detection_step as bad_channels,
)
from spikesorted.steps.bad_channel_detection import utils as bad_channel_utils
from spikesorted.utils import output_paths, utils
from spikesorted.validation import preprocessing_validation

if typing.TYPE_CHECKING:
    from spikesorted.validation import config_validation


@dataclasses.dataclass(frozen=True)
class PreprocessingStep(base.BasePipelineStep):
    """Preprocess one session and shank using the configured step order.

    The ``run()`` method wraps SpikeInterface's
    ``apply_preprocessing_pipeline()``, applying the steps of the config's
    ``preprocessing`` section in the order they are written.

    Parameters
    ----------
    session_name
        Name of the session to process.

    shank_id
        ID of the shank to process.

    config_path
        Path to the YAML pipeline configuration file containing the
        ``preprocessing`` settings.

    output_path
        The subject folder. The input recording is read from the session
        shank's ``input_data`` folder, and outputs are written beside it.

    session_names
        All sessions contributing to the bad-channel union. Required when
        loading union bad channels with ``combine_sessions`` enabled.

    See Also
    --------
    spikeinterface.preprocessing.apply_preprocessing_pipeline

    Notes
    -----
    The following are saved for the session shank:

    ``preprocessing_plots/``
        Traces before and after preprocessing, at the start, middle and end
        of the recording.

    ``recording/``
        The preprocessed data, saved when ``save_preprocessed_copy`` in the
        config's ``preprocessing`` section is true.

    ``metadata.json``
        A SpikeInterface JSON dump that later steps load the preprocessed
        recording from. When ``recording/`` is saved it points at that.
        Otherwise it points at the raw data and the preprocessing is
        recomputed on loading, so the raw data must stay where it is.

    Examples
    --------
    >>> PreprocessingStep(
    ...     session_name="ses-001",
    ...     shank_id="0",
    ...     config_path="config.yaml",
    ...     output_path="/derivatives/sub-001",
    ... ).run()
    """

    session_names: tuple[str, ...] = ()

    _step_name: typing.ClassVar[str] = "preprocessing"

    @classmethod
    def get_output_filepaths(
        cls, output_path: str | pathlib.Path, session_name: str, shank_id: str
    ) -> list[pathlib.Path]:
        """Return the output paths this step writes for a session shank.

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
            A list containing the session shank's folder for this step.
        """
        return [
            output_paths.get_step_output_folder_path(
                output_path, cls._step_name, session_name, shank_id
            )
        ]

    @classmethod
    def get_input_paths(
        cls,
        output_path: str | pathlib.Path,
        config: config_validation.Config,
        session_name: str,
        shank_id: str,
    ) -> list[pathlib.Path]:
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
            The CSV holding the bad channels when the ``preprocessing`` section
            includes ``remove_bad_channels`` or ``interpolate_bad_channels``:
            the shank's union CSV and session metadata with
            ``combine_sessions``, otherwise the session shank's bad-channel
            detection CSV. The session shank's artifact detection folder when
            it includes ``silence_periods``. With neither, the session shank's
            ``recording.json`` and ``recording_info.yaml``.
        """
        preprocessing_steps = config["preprocessing"]

        input_paths = []

        if (
            "remove_bad_channels" in preprocessing_steps
            or "interpolate_bad_channels" in preprocessing_steps
        ):
            if "combine_sessions" in config:
                input_paths.extend(
                    bad_channel_union_step.BadChannelUnionStep.get_output_filepaths(
                        output_path, shank_id
                    )
                )
            else:
                input_paths.append(
                    bad_channels.BadChannelDetectionStep.get_output_filepaths(
                        output_path, session_name, shank_id
                    )[0]
                )

        if "silence_periods" in preprocessing_steps:
            input_paths.append(
                artifact_detection_step.ArtifactDetectionStep.get_output_filepaths(
                    output_path, session_name, shank_id
                )[0]
            )

        if len(input_paths) == 0:
            input_paths.extend(
                input_data_step.InputDataStep.get_output_filepaths(
                    output_path, session_name, shank_id
                )
            )

        return input_paths

    def run(self, verbose: bool = True) -> None:
        """Preprocess the recording and save its plots, metadata and optional copy.

        Parameters
        ----------
        verbose
            Whether to print progress messages.
        """
        self.perform_checks()

        step_path = self.get_output_filepaths(
            self.output_path, self.session_name, self.shank_id
        )[0]
        shank_message = f", shank {self.shank_id}" if self.shank_id else ""
        utils.message_user(
            f"Preprocessing session {self.session_name}{shank_message}",
            verbose,
        )

        step_path.mkdir(parents=True, exist_ok=True)

        recording = si.load(
            input_data_step.InputDataStep.get_output_filepaths(
                self.output_path, self.session_name, self.shank_id
            )[0]
        )

        spikeinterface_kwargs = copy.deepcopy(self.config["preprocessing"])
        save_preprocessed_copy = spikeinterface_kwargs.pop(
            "save_preprocessed_copy", False
        )

        pipeline = self._convert_kwargs_to_spikeinterface_pipeline(
            spikeinterface_kwargs, recording, verbose
        )

        preprocessed_rec = spre.apply_preprocessing_pipeline(
            recording, pipeline, apply_precomputed_kwargs=True
        )

        preprocessing_plots.plot_preprocessing(
            recording,
            preprocessed_rec,
            step_path / "preprocessing_plots",
        )

        if save_preprocessed_copy:
            preprocessed_rec = preprocessed_rec.save(
                folder=step_path / "recording", verbose=verbose
            )

        preprocessed_rec.dump_to_json(
            step_path / "metadata.json", include_properties=True
        )

    def _convert_kwargs_to_spikeinterface_pipeline(
        self, spikeinterface_kwargs, recording, verbose
    ):
        """Load step inputs and convert kwargs to SpikeInterface's ordered list."""
        pipeline = []
        for step, kwargs in spikeinterface_kwargs.items():
            if step in ("remove_bad_channels", "interpolate_bad_channels"):
                if "combine_sessions" in self.config:
                    channel_ids_path, sessions_path = (
                        bad_channel_union_step.BadChannelUnionStep.get_output_filepaths(
                            self.output_path, self.shank_id
                        )
                    )
                    bad_channel_ids = bad_channel_utils.load_bad_channel_union_ids(
                        channel_ids_path, sessions_path, self.session_names
                    )
                else:
                    channel_ids_path = (
                        bad_channels.BadChannelDetectionStep.get_output_filepaths(
                            self.output_path, self.session_name, self.shank_id
                        )[0]
                    )
                    bad_channel_ids = bad_channel_utils.load_bad_channel_ids(
                        channel_ids_path
                    )

                utils.message_user(
                    f"Loading bad channels from: {channel_ids_path}", verbose
                )
                if len(bad_channel_ids) == 0:
                    continue
                else:
                    kwargs["bad_channel_ids"] = bad_channel_ids

                # Convert to SpikeInterface pipeline name
                if step == "remove_bad_channels":
                    step = "detect_and_remove_bad_channels"

            elif step == "silence_periods":
                kwargs["periods"] = artifact_utils.load_and_check_artefact_periods(
                    artifact_detection_step.ArtifactDetectionStep.get_output_filepaths(
                        self.output_path, self.session_name, self.shank_id
                    )[0],
                    recording,
                    verbose=verbose,
                )
            pipeline.append({"name": step, "params": kwargs})

        return pipeline

    # ----------------------------------------------------------------------------------
    # Checks
    # ----------------------------------------------------------------------------------

    def perform_checks(self) -> None:
        """Check preprocessing inputs and operation order."""
        super().perform_checks()

        # Check mutually exclusive bad channel handling steps
        if {"remove_bad_channels", "interpolate_bad_channels"} <= self.config[
            "preprocessing"
        ].keys():
            raise ValueError(
                "Cannot configure both bad-channel removal and interpolation."
            )

        # Check preprocessing steps are in a sensible order
        self._check_operation_order()

    def _check_operation_order(self) -> None:
        """Check the configured order without rearranging any operations."""
        user_operations = list(self.config["preprocessing"])

        user_filter_steps = [
            name
            for name in preprocessing_validation.TEMPORAL_FILTERS
            if name in user_operations
        ]
        user_referencing_steps = [
            name
            for name in preprocessing_validation.SPATIAL_OPERATIONS
            if name in user_operations
        ]

        if "remove_bad_channels" in user_operations and not self._is_before(
            "remove_bad_channels", user_filter_steps + user_referencing_steps
        ):
            raise ValueError(
                "remove_bad_channels must precede filtering and referencing steps."
            )

        for operation in ("interpolate_bad_channels", "silence_periods"):
            if operation in user_operations:
                for temporal_filter in user_filter_steps:
                    if not self._is_before(temporal_filter, [operation]):
                        raise ValueError(
                            f"The {operation} step must be after {temporal_filter}."
                        )

        for operation in ("interpolate_bad_channels", "phase_shift"):
            if operation in user_operations and not self._is_before(
                operation, user_referencing_steps
            ):
                raise ValueError(
                    f"{operation} must precede reference steps and spatial filtering."
                )

    def _is_before(self, lhs: str, rhs: list[str]) -> bool:
        """Return whether lhs precedes every operation in rhs.

        The caller supplies configured operations only. An empty rhs returns True.
        """
        user_operations = list(self.config["preprocessing"])
        lhs_index = user_operations.index(lhs)
        return all(lhs_index < user_operations.index(operation) for operation in rhs)
