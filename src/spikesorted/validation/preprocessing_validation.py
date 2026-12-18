"""Validate preprocessing configuration."""

import typing

TEMPORAL_FILTERS = (
    "filter",
    "bandpass_filter",
    "highpass_filter",
    "notch_filter",
    "gaussian_filter",
)

SPATIAL_OPERATIONS = ("common_reference", "highpass_spatial_filter")


def _validate_preprocessing_config(config: typing.Any) -> typing.Any:
    """Check the copy option without changing the preprocessing settings."""
    save_preprocessed_copy = config.get("save_preprocessed_copy", False)
    if not isinstance(save_preprocessed_copy, bool):
        raise ValueError(
            "preprocessing.save_preprocessed_copy must be true or false, "
            f"not {save_preprocessed_copy!r}."
        )
    return config
