"""Label the units of one postprocessed sorting result."""

from __future__ import annotations

import dataclasses
import pathlib
import typing

import pandas as pd
import spikeinterface as si
import spikeinterface.curation as scur

from spikesorted.steps import base, postprocessing_step
from spikesorted.utils import output_paths

if typing.TYPE_CHECKING:
    from spikesorted.validation import config_validation


@dataclasses.dataclass(frozen=True)
class CurationStep(base.BasePipelineStep):
    """Label each unit of a sorted recording, ready for manual curation.

    The ``run()`` method loads the postprocessing step's sorting analyzer and
    labels its units with each method in the config's ``curation`` section:
    ``bombcell``, ``unitrefine`` and ``threshold_metrics``. Units are only
    labelled, not removed, so the labels can be reviewed in
    spikeinterface-gui. Without ``combine_sessions`` in the config it runs on
    one session shank. With ``combine_sessions`` it runs on one shank's
    combined recording.

    Parameters
    ----------
    session_name
        Name of the sorted session. With ``combine_sessions`` in the config,
        pass ``CombineSessionsStep.combined_session_name``.

    shank_id
        ID of the sorted shank.

    config_path
        Path to the YAML pipeline configuration file containing the
        ``curation`` settings.

    output_path
        The subject folder. The sorting analyzer is read from it, and outputs
        are written beside it.

    See Also
    --------
    spikeinterface.curation.bombcell_label_units
    spikeinterface.curation.unitrefine_label_units
    spikeinterface.curation.threshold_metrics_label_units

    Notes
    -----
    The following are saved for the sorted recording:

    ``unit_labels.csv``
        One row per unit, with the unit ID and a label column for each
        configured method: ``bombcell_label``, ``unitrefine_label`` with
        ``unitrefine_probability``, and ``threshold_metrics_label``.

    Examples
    --------
    >>> CurationStep(
    ...     session_name="ses-001",
    ...     shank_id="0",
    ...     config_path="config.yaml",
    ...     output_path="/derivatives/sub-001",
    ... ).run()
    """

    _step_name: typing.ClassVar[str] = "curation"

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
            A list containing the session shank's postprocessing folder.
        """
        return postprocessing_step.PostprocessingStep.get_output_filepaths(
            output_path, session_name, shank_id
        )

    def run(self, verbose: bool = True) -> None:
        """Label the units with each configured method and save the labels.

        Parameters
        ----------
        verbose
            Whether to print progress messages.
        """
        self.perform_checks()

        step_path = self.get_output_filepaths(
            self.output_path, self.session_name, self.shank_id
        )[0]
        postprocessing_path = self.get_input_paths(
            self.output_path, self.config, self.session_name, self.shank_id
        )[0]

        analyzer = si.load(postprocessing_path / "sorting_analyzer")
        curation_config = self.config["curation"]

        method_labels = []

        if "bombcell" in curation_config:
            bombcell_labels = scur.bombcell_label_units(
                analyzer, **curation_config["bombcell"]
            )
            method_labels.append(
                bombcell_labels.rename(columns={"label": "bombcell_label"})
            )

        if "unitrefine" in curation_config:
            method_labels.append(
                scur.unitrefine_label_units(analyzer, **curation_config["unitrefine"])
            )

        if "threshold_metrics" in curation_config:
            method_labels.append(
                scur.threshold_metrics_label_units(
                    analyzer.get_metrics_extension_data(),
                    column_name="threshold_metrics_label",
                    **curation_config["threshold_metrics"],
                )
            )

        step_path.mkdir(parents=True, exist_ok=True)

        pd.concat(method_labels, axis=1).to_csv(
            step_path / "unit_labels.csv", index_label="unit_id"
        )
