"""Postprocessing per sorted recording."""


def get_postprocessing_input_paths(wildcards):
    """Return the folders a postprocessing job waits for.

    Parameters
    ----------
    wildcards
        The job's Snakemake wildcards.

    Returns
    -------
    input_paths
        The session shank's sorting folder and the folder of the preprocessed
        recording it was sorted from.
    """
    input_paths = []
    for input_path in PostprocessingStep.get_input_paths(
        OUTPUT_PATH, PIPELINE_CONFIG, wildcards.session, wildcards.shank
    ):
        input_paths.append(as_pattern(input_path))
    return input_paths


rule postprocessing:
    input:
        get_postprocessing_input_paths,
    output:
        directory(
            as_pattern(
                PostprocessingStep.get_output_path(
                    OUTPUT_PATH, "{session}", "{shank}"
                )
            )
        ),
    wildcard_constraints:
        session="|".join(re.escape(name) for name in SORTED_SESSION_NAMES),
    params:
        postprocessing_kwargs=PIPELINE_CONFIG["postprocessing"],
    run:
        PostprocessingStep(
            session_name=wildcards.session,
            shank_id=wildcards.shank,
            config_path=CONFIG_PATH,
            output_path=OUTPUT_PATH,
        ).run()
