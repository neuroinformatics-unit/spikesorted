"""Validation for shared step constructor arguments."""

from pathlib import Path

from pydantic import BaseModel, ConfigDict, field_validator


class _BaseStepArguments(BaseModel):
    """Validate shared constructor arguments without inspecting recording data."""

    model_config = ConfigDict(strict=True, arbitrary_types_allowed=True)

    session_name: str
    shank_id: str
    config_path: str | Path
    output_path: str | Path

    @field_validator("output_path")
    @classmethod
    def validate_output_path(cls, value: str | Path) -> str | Path:
        """Require an absolute output path, preserving the supplied value."""
        if not Path(value).is_absolute():
            raise ValueError("output_path must be an absolute path.")
        return value
