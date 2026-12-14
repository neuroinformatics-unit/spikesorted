"""Validate bad-channel detection configuration."""

import inspect
import typing

import pydantic
import spikeinterface.preprocessing as spre

si_detection_parameters = inspect.signature(
    spre.detect_bad_channels, eval_str=True
).parameters

config_fields: dict[str, typing.Any] = {}

# Create a pydantic model that includes all settings
# from SpikeInterface's `detect_bad_channels`.
for name, parameter in si_detection_parameters.items():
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


BadChannelDetectionConfigModel = pydantic.create_model(
    "BadChannelDetectionConfigModel",
    __config__=pydantic.ConfigDict(extra="forbid", strict=True),
    **config_fields,
)


def _validate_bad_channel_config(
    config: dict[str, typing.Any],
) -> dict[str, typing.Any]:
    """Check SI options without inserting defaults or returning a model."""
    if config.get("method") is None:
        raise ValueError("bad_channel_detection.method must be explicitly provided")

    BadChannelDetectionConfigModel.model_validate(config)

    if config.get("method") == "neighborhood_r2":
        raise ValueError(
            "neighborhood_r2 is not supported as it is developed for LFP stream."
        )

    return config
