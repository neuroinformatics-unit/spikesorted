"""Bad-channel union across sessions, once per shank."""


def get_bad_channel_union_targets():
    """Return the requested bad channel union outputs.

    Returns
    -------
    target_paths
        The output paths ``rule all`` requests for this step.
    """
    target_paths = []

    if "bad_channel_detection" in PIPELINE_CONFIG and "combine_sessions" in PIPELINE_CONFIG:
        for shank_id in SHANK_IDS:
            for output_filepath in bad_channel_union_step.BadChannelUnionStep.get_output_filepaths(
                OUTPUT_PATH, shank_id
            ):
                target_paths.append(output_filepath.as_posix())

    return target_paths


def get_bad_channel_union_input_paths(wildcards):
    """Return every session's bad-channel detection CSVs for a union job.

    Parameters
    ----------
    wildcards
        The job's Snakemake wildcards.

    Returns
    -------
    input_paths
        The bad channels and all channels CSVs for each session shank.
    """
    input_paths = []
    for input_path in bad_channel_union_step.BadChannelUnionStep.get_input_paths(
        OUTPUT_PATH, SESSION_NAMES, wildcards.shank_id
    ):
        input_paths.append(input_path.as_posix())

    return input_paths


if "bad_channel_detection" in PIPELINE_CONFIG and "combine_sessions" in PIPELINE_CONFIG:

    # One job per shank, waiting for that shank in every session.
    rule bad_channel_union:
        input:
            get_bad_channel_union_input_paths,
        output:
            bad_channel_union_step.BadChannelUnionStep.get_output_filepaths(
                OUTPUT_PATH, "{shank_id}"
            ),
        params:
            session_names=SESSION_NAMES,
        threads: int(config.get("n_jobs_local", 1))
        run:
            si.set_global_job_kwargs(n_jobs=resources.get("cpus_per_task", threads))

            bad_channel_union_step.BadChannelUnionStep(
                session_names=SESSION_NAMES,
                shank_id=wildcards.shank_id,
                output_path=OUTPUT_PATH,
            ).run()
