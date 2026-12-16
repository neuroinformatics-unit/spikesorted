"""Validate curation configuration."""

import inspect
import typing

import pydantic
import spikeinterface.curation as scur


def _create_config_model(
    model_name: str,
    si_function: typing.Callable,
    step_supplied_names: set[str],
) -> type[pydantic.BaseModel]:
    """Return a pydantic model of a SpikeInterface labelling function's options.

    Annotations are read without evaluating them, because SpikeInterface quotes
    ``pd.DataFrame`` annotations on the arguments the step supplies itself.

    Parameters
    ----------
    model_name
        Name of the created model.
    si_function
        The SpikeInterface function the config section's options are passed to.
    step_supplied_names
        Arguments the step supplies, or that are deprecated, so the config
        cannot set them.

    Returns
    -------
    config_model
        A strict model accepting only the function's remaining options.
    """
    config_fields: dict[str, typing.Any] = {}

    for name, parameter in inspect.signature(si_function).parameters.items():
        if name in step_supplied_names:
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

    return pydantic.create_model(
        model_name,
        __config__=pydantic.ConfigDict(extra="forbid", strict=True),
        **config_fields,
    )


BombcellConfigModel = _create_config_model(
    "BombcellConfigModel",
    scur.bombcell_label_units,
    {
        "sorting_analyzer",
        "external_metrics",
        "label_non_somatic",
        "split_non_somatic_good_mua",
    },
)

UnitRefineConfigModel = _create_config_model(
    "UnitRefineConfigModel",
    scur.unitrefine_label_units,
    {"sorting_analyzer"},
)

ThresholdMetricsConfigModel = _create_config_model(
    "ThresholdMetricsConfigModel",
    scur.threshold_metrics_label_units,
    {"metrics", "column_name"},
)

CurationConfigModel = pydantic.create_model(
    "CurationConfigModel",
    __config__=pydantic.ConfigDict(extra="forbid", strict=True),
    bombcell=(BombcellConfigModel, None),
    unitrefine=(UnitRefineConfigModel, None),
    threshold_metrics=(ThresholdMetricsConfigModel, None),
)


def _validate_curation_config(
    config: dict[str, typing.Any],
) -> dict[str, typing.Any]:
    """Check SI options without inserting defaults or returning a model."""
    if not config:
        raise ValueError(
            "curation must include at least one of: "
            f"{', '.join(CurationConfigModel.model_fields)}."
        )

    CurationConfigModel.model_validate(config)
    return config
