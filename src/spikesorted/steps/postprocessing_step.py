"""Postprocess one saved sorting result with its matching preprocessed recording."""

from __future__ import annotations

import copy
import dataclasses
import pathlib
import typing

import spikeinterface as si
import spikeinterface.metrics as sqm
import spikeinterface.sorters as ss

from spikesorted.steps import base
from spikesorted.steps.sorting import sorting_step
from spikesorted.utils import output_paths

if typing.TYPE_CHECKING:
    from spikesorted.validation import config_validation


@dataclasses.dataclass(frozen=True)
class PostprocessingStep(base.BasePipelineStep):
    """Save an analyzer and quality metrics for one sorted recording.

    The ``run()`` method pairs a sorting result with the preprocessed
    recording it was sorted from, computes the extensions in the config's
    ``postprocessing`` section, then the quality metrics. Without
    ``combine_sessions`` in the config it runs on one session shank. With
    ``combine_sessions`` it runs on one shank's combined recording.

    Parameters
    ----------
    session_name
        Name of the sorted session. With ``combine_sessions`` in the config,
        pass ``CombineSessionsStep.combined_session_name``.

    shank_id
        ID of the sorted shank.

    config_path
        Path to the YAML pipeline configuration file containing the
        ``postprocessing`` settings.

    output_path
        The subject folder. The sorting result and preprocessed recording are
        read from it, and outputs are written beside them.

    See Also
    --------
    spikeinterface.core.create_sorting_analyzer

    Notes
    -----
    The following are saved for the sorted recording:

    ``sorting_analyzer/``
        The SpikeInterface sorting analyzer with the computed extensions.

    ``quality_metrics.csv``
        One row per unit, with the unit ID and its quality metrics.

    Examples
    --------
    >>> PostprocessingStep(
    ...     session_name="ses-001",
    ...     shank_id="0",
    ...     config_path="config.yaml",
    ...     output_path="/derivatives/sub-001",
    ... ).run()
    """

    _step_name: typing.ClassVar[str] = "postprocessing"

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
        """Return the folders this step waits for, for a session shank.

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
            The session shank's sorting folder, then the folder of the
            preprocessed recording it was sorted from: the shank's combine
            sessions folder when the config includes ``combine_sessions``,
            otherwise the session shank's preprocessing folder.
        """
        sorting_path = sorting_step.SortingStep.get_output_filepaths(
            output_path, session_name, shank_id
        )[0]
        sorting_input_paths = sorting_step.SortingStep.get_input_paths(
            output_path, config, session_name, shank_id
        )

        return [sorting_path, *sorting_input_paths]

    def run(self, verbose: bool = True) -> None:
        """Compute configured extensions and export per-unit quality metrics.

        Parameters
        ----------
        verbose
            Whether to print progress messages.
        """
        self.perform_checks()

        step_path = self.get_output_filepaths(
            self.output_path, self.session_name, self.shank_id
        )[0]
        sorting_path, recording_path = self.get_input_paths(
            self.output_path, self.config, self.session_name, self.shank_id
        )

        extensions = copy.deepcopy(self.config["postprocessing"])
        sparsity_kwargs = extensions.pop("compute_sparsity", None)
        quality_metrics_kwargs = extensions.pop("quality_metrics")

        if quality_metrics_kwargs.get("metric_names") == "all":
            quality_metrics_kwargs["metric_names"] = sqm.get_quality_metric_list()

        recording = si.load(recording_path / "metadata.json")
        sorting = ss.read_sorter_folder(sorting_path, register_recording=False)

        analyzer = si.create_sorting_analyzer(
            sorting=sorting,
            recording=recording,
            format="binary_folder",
            folder=step_path / "sorting_analyzer",
            sparsity_kwargs=sparsity_kwargs,
        )
        analyzer.compute(extensions, verbose=verbose)
        analyzer.compute("quality_metrics", verbose=verbose, **quality_metrics_kwargs)

        analyzer.get_extension("quality_metrics").get_data().to_csv(
            step_path / "quality_metrics.csv", index_label="unit_id"
        )
