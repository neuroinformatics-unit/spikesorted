"""Validate bad-channel detection configuration."""

from inspect import Parameter, signature
from typing import Any

import spikeinterface.preprocessing as spre
from pydantic import ConfigDict, create_model

si_detection_parameters = signature(spre.detect_bad_channels, eval_str=True).parameters

config_fields: dict[str, Any] = {}

# Create a pydantic model that includes all settings
# from SpikeInterface's `detect_bad_channels`.
for name, parameter in si_detection_parameters.items():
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


BadChannelDetectionConfigModel = create_model(
    "BadChannelDetectionConfigModel",
    __config__=ConfigDict(extra="forbid", strict=True),
    **config_fields,
)


def _validate_bad_channel_config(config: dict[str, Any]) -> dict[str, Any]:
    """Check SI options without inserting defaults or returning a model."""
    if config.get("method") is None:
        raise ValueError("bad_channel_detection.method must be explicitly provided")

    BadChannelDetectionConfigModel.model_validate(config)

    if config.get("method") == "neighborhood_r2":
        raise ValueError(
            "neighborhood_r2 is not supported as it is developed for LFP stream."
        )

    return config
