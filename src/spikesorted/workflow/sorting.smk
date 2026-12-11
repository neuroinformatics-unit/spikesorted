"""Spike sorting per session shank, or per shank when sessions are combined."""


def get_sorting_targets():
    """Return the requested sorting outputs.

    Returns
    -------
    target_paths
        The output paths ``rule all`` requests for this step.
    """
    target_paths = []

    combine_sessions = "combine_sessions" in PIPELINE_CONFIG

    if combine_sessions:
        for shank_id in SHANK_IDS:
            for output_filepath in SortingStep.get_output_filepaths(
                OUTPUT_PATH, CombineSessionsStep.combined_session_name, shank_id
            ):
                target_paths.append(output_filepath.as_posix())
    else:
        for session_shank in SESSION_SHANK_NAMES:
            for output_filepath in SortingStep.get_output_filepaths(
                OUTPUT_PATH, session_shank["session"], session_shank["shank"]
            ):
                target_paths.append(output_filepath.as_posix())

    return target_paths


if "combine_sessions" in PIPELINE_CONFIG:
    # Sessions are sorted together, as the combined recording.
    SORTED_SESSION_NAMES = (CombineSessionsStep.combined_session_name,)
else:
    SORTED_SESSION_NAMES = SESSION_NAMES


def get_sorting_input_paths(wildcards):
    """Return the folder a sorting job waits for.

    Parameters
    ----------
    wildcards
        The job's Snakemake wildcards.

    Returns
    -------
    input_paths
        The shank's combine sessions folder when sessions are combined,
        otherwise the session shank's preprocessing folder.
    """
    input_paths = []
    for input_path in SortingStep.get_input_paths(
        OUTPUT_PATH, PIPELINE_CONFIG, wildcards.session_name, wildcards.shank_id
    ):
        input_paths.append(input_path.as_posix())
    return input_paths


rule sorting:
    input:
        get_sorting_input_paths,
    output:
        directory(
            SortingStep.get_output_filepaths(
                OUTPUT_PATH, "{session_name}", "{shank_id}"
            )
        ),
    wildcard_constraints:
        session_name="|".join(re.escape(name) for name in SORTED_SESSION_NAMES),
    params:
        sorting_kwargs=PIPELINE_CONFIG["sorting"],
    resources:
        **get_gpu_resources(SortingStep),
    threads: int(config.get("n_jobs_local", 1))
    run:
        si.set_global_job_kwargs(n_jobs=threads)

        SortingStep(
            session_name=wildcards.session_name,
            shank_id=wildcards.shank_id,
            config_path=config["config_path"],
            output_path=OUTPUT_PATH,
        ).run()
