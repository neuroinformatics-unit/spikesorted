"""Validate raw-data quality metrics configuration."""

from inspect import Parameter, signature
from typing import Any, cast

from pydantic import ConfigDict, Field, create_model
from spikeinterface.qualitycontrol import raw_data_quality_metrics

_raw_metric_constraints: dict[str, dict[str, Any]] = {
    "first_chunk_time_s": {"ge": 0, "allow_inf_nan": False},
    "chunk_size_s": {"gt": 0, "allow_inf_nan": False},
    "num_chunks": {"gt": 0},
    "rolling_rms_window_size_s": {"gt": 0, "allow_inf_nan": False},
}

RawDataQualityMetricsConfig = create_model(
    "RawDataQualityMetricsConfig",
    __config__=ConfigDict(extra="forbid", strict=True),
    **cast(
        dict[str, Any],
        {
            name: (
                parameter.annotation,
                Field(
                    default=parameter.default,
                    **_raw_metric_constraints.get(name, {}),
                ),
            )
            for name, parameter in signature(
                raw_data_quality_metrics, eval_str=True
            ).parameters.items()
            # The step supplies raw AP data, folder and verbosity. Separate LFP
            # input is unsupported; SI creates the default preprocessed view.
            if name
            not in {
                "raw_ap_recording",
                "raw_lfp_recording",
                "preprocessed_ap_recording",
                "folder",
                "verbose",
            }
            and parameter.kind
            in (Parameter.POSITIONAL_OR_KEYWORD, Parameter.KEYWORD_ONLY)
        },
    ),
)


def _validate_raw_data_quality_metrics_config(
    config: dict[str, Any],
) -> dict[str, Any]:
    """Validate metric options while preserving the supplied dictionary."""
    RawDataQualityMetricsConfig.model_validate(config)
    return config
