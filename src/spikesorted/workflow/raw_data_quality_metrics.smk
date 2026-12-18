"""Raw-data quality metrics per session shank."""


def get_raw_data_quality_metrics_targets():
    """Return the requested raw data quality metrics outputs.

    Returns
    -------
    target_paths
        The output paths ``rule all`` requests for this step.
    """
    target_paths = []

    if "raw_data_quality_metrics" in PIPELINE_CONFIG:
        for session_shank in SESSION_SHANK_NAMES:
            for output_filepath in raw_data_quality_metrics_step.RawDataQualityMetricsStep.get_output_filepaths(
                OUTPUT_PATH, session_shank["session"], session_shank["shank"]
            ):
                target_paths.append(output_filepath.as_posix())

    return target_paths


def get_raw_data_quality_metrics_input_paths(wildcards):
    """Return the paths a raw-data quality metrics job waits for.

    Parameters
    ----------
    wildcards
        The job's Snakemake wildcards.

    Returns
    -------
    input_paths
        The session shank's input data files, plus bad-channel inputs when
        the config includes ``bad_channel_detection``.
    """
    input_paths = []
    for input_path in raw_data_quality_metrics_step.RawDataQualityMetricsStep.get_input_paths(
        OUTPUT_PATH, PIPELINE_CONFIG, wildcards.session_name, wildcards.shank_id
    ):
        input_paths.append(input_path.as_posix())

    return input_paths


if "raw_data_quality_metrics" in PIPELINE_CONFIG:

    rule raw_data_quality_metrics:
        input:
            get_raw_data_quality_metrics_input_paths,
        output:
            raw_data_quality_metrics_step.RawDataQualityMetricsStep.get_output_filepaths(
                OUTPUT_PATH, "{session_name}", "{shank_id}"
            ),
        params:
            metrics_kwargs=PIPELINE_CONFIG["raw_data_quality_metrics"],
        threads: int(config.get("n_jobs_local", 1))
        run:
            si.set_global_job_kwargs(n_jobs=resources.get("cpus_per_task", threads))

            raw_data_quality_metrics_step.RawDataQualityMetricsStep(
                session_name=wildcards.session_name,
                session_names=SESSION_NAMES,
                shank_id=wildcards.shank_id,
                config_path=config["config_path"],
                output_path=OUTPUT_PATH,
            ).run()
