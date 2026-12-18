"""Spike sorting step for one session shank, or one shank's combined sessions."""

from __future__ import annotations

import dataclasses
import pathlib
import typing
import warnings

import spikeinterface as si
import spikeinterface.sorters as ss

from spikesorted.steps import base, combine_sessions_step, preprocessing_step
from spikesorted.steps.sorting import sorter_installation
from spikesorted.utils import output_paths

if typing.TYPE_CHECKING:
    from spikesorted.validation import config_validation


@dataclasses.dataclass(frozen=True)
class SortingStep(base.BasePipelineStep):
    """Sort one preprocessed recording with the configured sorter.

    The ``run()`` method wraps SpikeInterface's ``run_sorter()``. Without
    ``combine_sessions`` in the config it sorts one session shank's
    preprocessed recording. With ``combine_sessions`` it sorts one shank's
    combined recording.

    Parameters
    ----------
    session_name
        Name of the session to sort. With ``combine_sessions`` in the config,
        pass ``CombineSessionsStep.combined_session_name``.

    shank_id
        ID of the shank to sort.

    config_path
        Path to the YAML pipeline configuration file containing the
        ``sorting`` settings.

    output_path
        The subject folder. The preprocessed recording is read from it, and
        the sorting output is written beside it.

    See Also
    --------
    spikeinterface.sorters.run_sorter

    Examples
    --------
    >>> SortingStep(
    ...     session_name="ses-001",
    ...     shank_id="0",
    ...     config_path="config.yaml",
    ...     output_path="/derivatives/sub-001",
    ... ).run()
    """

    _step_name: typing.ClassVar[str] = "sorting"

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
        """Return the folder this step waits for, for a session shank.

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
            The shank's combine sessions folder when the config includes
            ``combine_sessions``, otherwise the session shank's preprocessing
            folder.
        """
        if "combine_sessions" in config:
            return [
                combine_sessions_step.CombineSessionsStep.get_output_filepaths(
                    output_path, shank_id
                )[0]
            ]
        else:
            return [
                preprocessing_step.PreprocessingStep.get_output_filepaths(
                    output_path, session_name, shank_id
                )[0]
            ]

    def run(self, verbose: bool = True) -> None:
        """Run the configured sorter and retain SpikeInterface's output files.

        Parameters
        ----------
        verbose
            Whether to print progress messages.
        """
        self.perform_checks()

        step_path = self.get_output_filepaths(
            self.output_path, self.session_name, self.shank_id
        )[0]

        (input_path,) = self.get_input_paths(
            self.output_path, self.config, self.session_name, self.shank_id
        )

        recording = si.load(input_path / "metadata.json")

        ss.run_sorter(
            sorter_name=self.config["sorting"]["sorter"],
            recording=recording,
            folder=step_path,
            verbose=verbose,
            **self.config["sorting"].get("params", {}),
        )

    def perform_checks(self) -> None:
        """Check preprocessing and the selected sorter's runtime requirements."""
        super().perform_checks()

        self._check_preprocessing_config()

        sorter_name = self.config["sorting"]["sorter"]
        if sorter_name == "kilosort2_5":
            sorter_installation.register_installed_kilosort("kilosort2_5")
        elif sorter_name == "kilosort3":
            sorter_installation.register_installed_kilosort("kilosort3")
        elif sorter_name == "kilosort4":
            import torch

            if torch.cuda.is_available():
                print("Kilosort4 will run on the GPU.", flush=True)
            else:
                warnings.warn(
                    "No GPU is available to PyTorch, so Kilosort4 will run on "
                    "the CPU, which is much slower. Check that the job was "
                    "given a GPU and that PyTorch is installed with CUDA support.",
                    stacklevel=2,
                )

    def _check_preprocessing_config(self) -> None:
        """Check for duplicated preprocessing between the pipeline and sorter."""
        # TODO: Check filtering, referencing, whitening, and motion correction
        # against the selected sorter's effective parameters, including defaults.
        # if kilosort1..3 (whitened, filtering, CMR, motion correction)
        # if kilosort 4 (whitened, filtering, CMR, motion correction)
        # check mountainsort
        # check lupin, spyking circus, dartsort
        pass
