"""Combine each shank's preprocessed sessions."""


def get_combine_sessions_targets():
    """Return the requested combine sessions outputs.

    Returns
    -------
    target_paths
        The output paths ``rule all`` requests for this step.
    """
    target_paths = []

    combine_sessions = "combine_sessions" in PIPELINE_CONFIG

    if combine_sessions:
        for shank_id in SHANK_IDS:
            for output_filepath in combine_sessions_step.CombineSessionsStep.get_output_filepaths(
                OUTPUT_PATH, shank_id
            ):
                target_paths.append(output_filepath.as_posix())

    return target_paths


def get_combine_sessions_input_paths(wildcards):
    """Return every session's preprocessing folder for a combine sessions job.

    Parameters
    ----------
    wildcards
        The job's Snakemake wildcards.

    Returns
    -------
    input_paths
        One preprocessing folder per session, for the job's shank.
    """
    input_paths = []
    for input_path in combine_sessions_step.CombineSessionsStep.get_input_paths(
        OUTPUT_PATH, SESSION_NAMES, wildcards.shank_id
    ):
        input_paths.append(input_path.as_posix())
    return input_paths


if "combine_sessions" in PIPELINE_CONFIG:

    # One job per shank, waiting for that shank in every session.
    rule combine_sessions:
        input:
            get_combine_sessions_input_paths,
        output:
            directory(
                combine_sessions_step.CombineSessionsStep.get_output_filepaths(
                    OUTPUT_PATH, "{shank_id}"
                )
            ),
        params:
            session_names=SESSION_NAMES,
            combine_kwargs=PIPELINE_CONFIG["combine_sessions"],
        threads: int(config.get("n_jobs_local", 1))
        run:
            si.set_global_job_kwargs(n_jobs=resources.get("cpus_per_task", threads))

            combine_sessions_step.CombineSessionsStep(
                session_names=SESSION_NAMES,
                shank_id=wildcards.shank_id,
                config_path=config["config_path"],
                output_path=OUTPUT_PATH,
            ).run()
