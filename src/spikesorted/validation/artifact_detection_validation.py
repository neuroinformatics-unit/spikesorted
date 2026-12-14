"""Validate saturation artifact detection configuration."""

import inspect
import typing

import pydantic
import spikeinterface.preprocessing as spre

config_fields: dict[str, typing.Any] = {}

for name, parameter in inspect.signature(
    spre.detect_saturation_periods, eval_str=True
).parameters.items():
    if name in {"recording", "job_kwargs"}:
        continue

    if parameter.kind not in (
        inspect.Parameter.POSITIONAL_OR_KEYWORD,
        inspect.Parameter.KEYWORD_ONLY,
    ):
        continue

    if parameter.annotation is inspect.Parameter.empty:
        parameter_type: typing.Any = typing.Any
    else:
        parameter_type = parameter.annotation

    if parameter.default is inspect.Parameter.empty:
        default_value = ...
    else:
        default_value = parameter.default

    config_fields[name] = (parameter_type, default_value)

# This pipeline currently requires a user-supplied threshold, not metadata lookup.
config_fields["saturation_threshold_uV"] = (float, ...)

SaturationConfigModel = pydantic.create_model(
    "SaturationConfigModel",
    __config__=pydantic.ConfigDict(extra="forbid", strict=True),
    **config_fields,
)

ArtifactDetectionConfigModel = pydantic.create_model(
    "ArtifactDetectionConfigModel",
    __config__=pydantic.ConfigDict(extra="forbid", strict=True),
    saturation=(SaturationConfigModel, ...),
)


def _validate_artifact_detection_config(
    config: dict[str, typing.Any],
) -> dict[str, typing.Any]:
    """Check saturation options without inserting defaults or returning a model."""
    ArtifactDetectionConfigModel.model_validate(config)
    return config
