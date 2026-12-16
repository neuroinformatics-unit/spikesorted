"""Snakemake rule names in logical pipeline order."""

PIPELINE_STEP_NAMES = (
    "input_data",
    "bad_channel_detection",
    "bad_channel_union",
    "raw_data_quality_metrics",
    "artifact_detection",
    "preprocessing",
    "combine_sessions",
    "sorting",
    "postprocessing",
    "curation",
)
