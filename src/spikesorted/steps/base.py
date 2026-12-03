"""Base class for the pipeline steps that process one session shank."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar

from spikesorted.utils.output_paths import get_step_output_path
from spikesorted.utils.utils import load_pipeline_config
from spikesorted.validation.steps_validation import _BaseStepArguments

if TYPE_CHECKING:
    from spikesorted.validation.config_validation import PipelineConfig


@dataclass(frozen=True)
class BasePipelineStep:
    """The base PipelineStep that defines methods and sets up shared attributes.

    A frozen dataclass is used, to ensure attributes cannot easily be mutated.

    Parameters
    ----------
    session_name
        Name of the session to process.
    shank_id
        ID of the shank to process.
    config_path
        The path to a YAML PipelineConfig.
    output_path
        The subject folder. The step reads its inputs from it and writes its
        outputs for the session shank below it.
    """

    session_name: str
    shank_id: str
    config_path: str | Path
    output_path: str | Path

    _step_name: ClassVar[str]

    _highpass_freq_min: ClassVar[float] = 300

    _config: PipelineConfig = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        """Validate all attributes and store loaded / computed attributes."""
        _BaseStepArguments.model_validate(
            {
                "session_name": self.session_name,
                "shank_id": self.shank_id,
                "config_path": self.config_path,
                "output_path": self.output_path,
            }
        )
        loaded_config = load_pipeline_config(self.config_path)
        object.__setattr__(self, "_config", loaded_config)

    @property
    def config(self) -> PipelineConfig:
        """Return the dictionary loaded at construction, without rereading disk."""
        return self._config

    @classmethod
    def get_output_filepaths(
        cls, output_path: str | Path, session_name: str, shank_id: str
    ) -> list[Path]:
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
            get_step_output_path(output_path, cls._step_name, session_name, shank_id)
        ]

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

    def needs_gpu(self) -> bool:
        """Report whether the configured step requires a GPU."""
        raise NotImplementedError
