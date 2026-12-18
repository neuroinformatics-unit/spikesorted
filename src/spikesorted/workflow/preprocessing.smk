"""Preprocessing per session shank."""


def get_preprocessing_targets():
    """Return the requested preprocessing outputs.

    Returns
    -------
    target_paths
        The output paths ``rule all`` requests for this step.
    """
    target_paths = []

    for session_shank in SESSION_SHANK_NAMES:
        for output_filepath in preprocessing_step.PreprocessingStep.get_output_filepaths(
            OUTPUT_PATH, session_shank["session"], session_shank["shank"]
        ):
            target_paths.append(output_filepath.as_posix())

    return target_paths


def get_preprocessing_input_paths(wildcards):
    """Return the paths a preprocessing job waits for.

    Parameters
    ----------
    wildcards
        The job's Snakemake wildcards.

    Returns
    -------
    input_paths
        The session shank's bad channels and artifact detection folder when
        the ``preprocessing`` section has steps that use them, otherwise its
        input data files.
    """
    input_paths = []
    for input_path in preprocessing_step.PreprocessingStep.get_input_paths(
        OUTPUT_PATH, PIPELINE_CONFIG, wildcards.session_name, wildcards.shank_id
    ):
        input_paths.append(input_path.as_posix())
    return input_paths


rule preprocessing:
    input:
        get_preprocessing_input_paths,
    output:
        directory(
            preprocessing_step.PreprocessingStep.get_output_filepaths(
                OUTPUT_PATH, "{session_name}", "{shank_id}"
            )
        ),
    params:
        # As a list, so reordering the steps counts as a change.
        preprocessing_kwargs=list(PIPELINE_CONFIG["preprocessing"].items()),
    threads: int(config.get("n_jobs_local", 1))
    run:
        si.set_global_job_kwargs(n_jobs=resources.get("cpus_per_task", threads))

        preprocessing_step.PreprocessingStep(
            session_name=wildcards.session_name,
            session_names=SESSION_NAMES,
            shank_id=wildcards.shank_id,
            config_path=config["config_path"],
            output_path=OUTPUT_PATH,
        ).run()
