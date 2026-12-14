"""Bad-channel detection per session shank."""


def get_bad_channel_detection_targets():
    """Return the requested bad channel detection outputs.

    Returns
    -------
    target_paths
        The output paths ``rule all`` requests for this step.
    """
    target_paths = []

    if "bad_channel_detection" in PIPELINE_CONFIG:
        for session_shank in SESSION_SHANK_NAMES:
            for output_filepath in bad_channel_detection_step.BadChannelDetectionStep.get_output_filepaths(
                OUTPUT_PATH, session_shank["session"], session_shank["shank"]
            ):
                target_paths.append(output_filepath.as_posix())

    return target_paths


def get_bad_channel_detection_input_paths(wildcards):
    """Return the input data files a bad-channel detection job reads.

    Parameters
    ----------
    wildcards
        The job's Snakemake wildcards.

    Returns
    -------
    input_paths
        The session shank's input data files.
    """
    input_paths = []
    for input_path in bad_channel_detection_step.BadChannelDetectionStep.get_input_paths(
        OUTPUT_PATH, wildcards.session_name, wildcards.shank_id
    ):
        input_paths.append(input_path.as_posix())
    return input_paths


if "bad_channel_detection" in PIPELINE_CONFIG:

    rule bad_channel_detection:
        input:
            get_bad_channel_detection_input_paths,
        output:
            bad_channel_detection_step.BadChannelDetectionStep.get_output_filepaths(
                OUTPUT_PATH, "{session_name}", "{shank_id}"
            ),
        params:
            detection_kwargs=PIPELINE_CONFIG["bad_channel_detection"],
        threads: int(config.get("n_jobs_local", 1))
        run:
            si.set_global_job_kwargs(n_jobs=resources.get("cpus_per_task", threads))

            bad_channel_detection_step.BadChannelDetectionStep(
                session_name=wildcards.session_name,
                shank_id=wildcards.shank_id,
                config_path=config["config_path"],
                output_path=OUTPUT_PATH,
            ).run()
