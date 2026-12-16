"""Validate pipeline configuration using SpikeInterface's declared parameters."""

import typing

import pydantic
import typing_extensions

from spikesorted.validation import (
    artifact_detection_validation,
    bad_channel_detection_validation,
    combine_sessions_validation,
    curation_validation,
    preprocessing_validation,
    raw_data_quality_metrics_validation,
)


@pydantic.with_config(pydantic.ConfigDict(extra="forbid", strict=True))
class Config(typing_extensions.TypedDict, total=False):
    """Bring together the configuration validators for each step.

    Each implemented step validator defines its allowed options, types and
    value constraints. Pydantic checks the supplied configuration against
    these definitions and raises an error when validation fails.
    """

    bad_channel_detection: typing.Annotated[
        dict[str, typing.Any],
        pydantic.AfterValidator(
            bad_channel_detection_validation._validate_bad_channel_config
        ),
    ]
    raw_data_quality_metrics: typing.Annotated[
        dict[str, typing.Any],
        pydantic.AfterValidator(
            raw_data_quality_metrics_validation._validate_raw_data_quality_metrics_config
        ),
    ]
    artifact_detection: typing.Annotated[
        dict[str, typing.Any],
        pydantic.AfterValidator(
            artifact_detection_validation._validate_artifact_detection_config
        ),
    ]
    artifact_curation: typing.Any
    preprocessing: typing.Annotated[
        typing.Any,
        pydantic.AfterValidator(
            preprocessing_validation._validate_preprocessing_config
        ),
    ]
    combine_sessions: combine_sessions_validation.CombineSessionsConfig
    sorting: typing.Any
    postprocessing: typing.Any
    curation: typing.Annotated[
        dict[str, typing.Any],
        pydantic.AfterValidator(curation_validation._validate_curation_config),
    ]


_pipeline_config_adapter: pydantic.TypeAdapter[Config] = pydantic.TypeAdapter(Config)


def validate_config(config: object) -> Config:
    """Return a validated dictionary without adding defaults or coercing values.

    Called by ``load_pipeline_config()`` after reading the YAML, including
    during CLI setup before Snakemake starts and when steps load their config.

    ``_pipeline_config_adapter.validate_python(config)`` runs Pydantic's
    validation using ``Config`` above. Its ``AfterValidator`` entries check
    each section's options through the corresponding step validator, where
    implemented.

    The checks below additionally ensure required sections are present
    and check the dependencies between steps. For example, bad channel detection
    must be accompanied by a bad channel handling step during preprocessing.
    Recording-dependent checks run separately in the steps.

    Parameters
    ----------
    config
        Configuration read from YAML.

    Returns
    -------
    validated_config
        The validated configuration, preserving the supplied option values.
    """
    validated_config = _pipeline_config_adapter.validate_python(config)

    if "preprocessing" not in validated_config:
        raise ValueError("The config must include a preprocessing section.")

    if "sorting" not in validated_config:
        raise ValueError("The config must include a sorting section.")

    if "postprocessing" not in validated_config:
        raise ValueError("The config must include a postprocessing section.")

    if "curation" not in validated_config:
        raise ValueError("The config must include a curation section.")

    preprocessing_steps = validated_config["preprocessing"]

    if (
        "silence_periods" in preprocessing_steps
        and "artifact_detection" not in validated_config
    ):
        raise ValueError("preprocessing.silence_periods requires artifact_detection.")

    if (
        "artifact_detection" in validated_config
        and "silence_periods" not in preprocessing_steps
    ):
        raise ValueError("artifact_detection requires preprocessing.silence_periods.")

    handles_bad_channels = (
        "remove_bad_channels" in preprocessing_steps
        or "interpolate_bad_channels" in preprocessing_steps
    )
    if handles_bad_channels and "bad_channel_detection" not in validated_config:
        raise ValueError(
            "preprocessing.remove_bad_channels or interpolate_bad_channels "
            "requires bad_channel_detection."
        )

    if "bad_channel_detection" in validated_config and not handles_bad_channels:
        raise ValueError(
            "bad_channel_detection requires preprocessing.remove_bad_channels "
            "or interpolate_bad_channels."
        )

    if (
        "preprocessing" in validated_config
        and "combine_sessions" in validated_config
        and validated_config["preprocessing"].get("save_preprocessed_copy", False)
        and validated_config["combine_sessions"].get("save_preprocessed_copy", False)
    ):
        raise ValueError(
            "save_preprocessed_copy cannot be true for both preprocessing and "
            "combine_sessions. Set it to true in only one of them."
        )

    return validated_config
