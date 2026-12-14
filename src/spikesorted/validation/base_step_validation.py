"""Validation for shared step constructor arguments."""

import pathlib

import pydantic


class _BaseStepArguments(pydantic.BaseModel):
    """Validate shared constructor arguments without inspecting recording data."""

    model_config = pydantic.ConfigDict(strict=True, arbitrary_types_allowed=True)

    session_name: str
    shank_id: str
    config_path: str | pathlib.Path
    output_path: str | pathlib.Path

    @pydantic.field_validator("output_path")
    @classmethod
    def validate_output_path(cls, value: str | pathlib.Path) -> str | pathlib.Path:
        """Require an absolute output path, preserving the supplied value."""
        if not pathlib.Path(value).is_absolute():
            raise ValueError("output_path must be an absolute path.")
        return value
