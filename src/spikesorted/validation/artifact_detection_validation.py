"""Validate saturation artifact detection configuration."""

from inspect import Parameter, signature
from typing import Any

import spikeinterface.preprocessing as spre
from pydantic import ConfigDict, create_model

config_fields: dict[str, Any] = {}

for name, parameter in signature(
    spre.detect_saturation_periods, eval_str=True
).parameters.items():
    if name in {"recording", "job_kwargs"}:
        continue

    if parameter.kind not in (Parameter.POSITIONAL_OR_KEYWORD, Parameter.KEYWORD_ONLY):
        continue

    if parameter.annotation is Parameter.empty:
        parameter_type: Any = Any
    else:
        parameter_type = parameter.annotation

    if parameter.default is Parameter.empty:
        default_value = ...
    else:
        default_value = parameter.default

    config_fields[name] = (parameter_type, default_value)

# This pipeline currently requires a user-supplied threshold, not metadata lookup.
config_fields["saturation_threshold_uV"] = (float, ...)

SaturationConfigModel = create_model(
    "SaturationConfigModel",
    __config__=ConfigDict(extra="forbid", strict=True),
    **config_fields,
)

ArtifactDetectionConfigModel = create_model(
    "ArtifactDetectionConfigModel",
    __config__=ConfigDict(extra="forbid", strict=True),
    saturation=(SaturationConfigModel, ...),
)


def _validate_artifact_detection_config(config: dict[str, Any]) -> dict[str, Any]:
    """Check saturation options without inserting defaults or returning a model."""
    ArtifactDetectionConfigModel.model_validate(config)
    return config
