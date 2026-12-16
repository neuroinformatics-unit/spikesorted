"""Unit labelling per postprocessed recording."""


def get_curation_targets():
    """Return the requested curation outputs.

    Returns
    -------
    target_paths
        The output paths ``rule all`` requests for this step.
    """
    target_paths = []

    combine_sessions = "combine_sessions" in PIPELINE_CONFIG

    if "curation" in PIPELINE_CONFIG:
        if combine_sessions:
            for shank_id in SHANK_IDS:
                for output_filepath in curation_step.CurationStep.get_output_filepaths(
                    OUTPUT_PATH, combine_sessions_step.CombineSessionsStep.combined_session_name, shank_id
                ):
                    target_paths.append(output_filepath.as_posix())
        else:
            for session_shank in SESSION_SHANK_NAMES:
                for output_filepath in curation_step.CurationStep.get_output_filepaths(
                    OUTPUT_PATH, session_shank["session"], session_shank["shank"]
                ):
                    target_paths.append(output_filepath.as_posix())

    return target_paths


def get_curation_input_paths(wildcards):
    """Return the folder a curation job waits for.

    Parameters
    ----------
    wildcards
        The job's Snakemake wildcards.

    Returns
    -------
    input_paths
        The session shank's postprocessing folder.
    """
    input_paths = []
    for input_path in curation_step.CurationStep.get_input_paths(
        OUTPUT_PATH, PIPELINE_CONFIG, wildcards.session_name, wildcards.shank_id
    ):
        input_paths.append(input_path.as_posix())
    return input_paths


if "curation" in PIPELINE_CONFIG:

    rule curation:
        input:
            get_curation_input_paths,
        output:
            directory(
                curation_step.CurationStep.get_output_filepaths(
                    OUTPUT_PATH, "{session_name}", "{shank_id}"
                )
            ),
        wildcard_constraints:
            session_name="|".join(re.escape(name) for name in SORTED_SESSION_NAMES),
        params:
            curation_kwargs=PIPELINE_CONFIG["curation"],
        threads: int(config.get("n_jobs_local", 1))
        run:
            si.set_global_job_kwargs(n_jobs=resources.get("cpus_per_task", threads))

            curation_step.CurationStep(
                session_name=wildcards.session_name,
                shank_id=wildcards.shank_id,
                config_path=config["config_path"],
                output_path=OUTPUT_PATH,
            ).run()
