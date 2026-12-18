"""Base class for the pipeline steps that process one session shank."""

from __future__ import annotations

import dataclasses
import pathlib
import typing

from spikesorted.utils import utils
from spikesorted.validation import base_step_validation

if typing.TYPE_CHECKING:
    from spikesorted.validation import config_validation


@dataclasses.dataclass(frozen=True)
class BasePipelineStep:
    """The base PipelineStep that defines methods and sets up shared attributes.

    Parameters
    ----------
    session_name
        Name of the session to process.
    shank_id
        ID of the shank to process.
    config_path
        The path to a YAML Config.
    output_path
        The subject folder. The step reads its inputs from it and writes its
        outputs for the session shank below it.
    """

    session_name: str
    shank_id: str
    config_path: str | pathlib.Path
    output_path: str | pathlib.Path

    _step_name: typing.ClassVar[str]

    _highpass_freq_min: typing.ClassVar[float] = 300

    _config: config_validation.Config = dataclasses.field(
        init=False, repr=False, compare=False
    )

    def __post_init__(self) -> None:
        """Validate all attributes and store loaded / computed attributes."""
        base_step_validation._BaseStepArguments.model_validate(
            {
                "session_name": self.session_name,
                "shank_id": self.shank_id,
                "config_path": self.config_path,
                "output_path": self.output_path,
            }
        )
        loaded_config = utils.load_pipeline_config(self.config_path)
        object.__setattr__(self, "_config", loaded_config)

    @property
    def config(self) -> config_validation.Config:
        """Return the dictionary loaded at construction, without rereading disk."""
        return self._config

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
        raise NotImplementedError

    def perform_checks(self) -> None:
        """Check the step is configured."""
        if self._step_name not in self.config:
            raise ValueError(
                f"The config has no '{self._step_name}' section, "
                f"which is required to run the {self._step_name} step."
            )

    def run(self, verbose: bool = True) -> None:
        """Perform checks and execute the step, saving its outputs."""
        raise NotImplementedError
