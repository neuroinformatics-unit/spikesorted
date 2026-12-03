"""Artifact detection per session shank."""


def get_artifact_detection_targets():
    """Return the requested artifact detection outputs.

    Returns
    -------
    target_paths
        The output paths ``rule all`` requests for this step.
    """
    target_paths = []

    if "artifact_detection" in PIPELINE_CONFIG:
        for session_shank in SESSION_SHANK_NAMES:
            for output_filepath in ArtifactDetectionStep.get_output_filepaths(
                OUTPUT_PATH, session_shank["session"], session_shank["shank"]
            ):
                target_paths.append(output_filepath.as_posix())

    return target_paths


def get_artifact_detection_input_paths(wildcards):
    """Return the paths an artifact detection job waits for.

    Parameters
    ----------
    wildcards
        The job's Snakemake wildcards.

    Returns
    -------
    input_paths
        The files holding the session shank's bad channels when the config
        includes ``bad_channel_detection``, otherwise its input data files.
    """
    input_paths = []
    for input_path in ArtifactDetectionStep.get_input_paths(
        OUTPUT_PATH, PIPELINE_CONFIG, wildcards.session_name, wildcards.shank_id
    ):
        input_paths.append(input_path.as_posix())
    return input_paths


if "artifact_detection" in PIPELINE_CONFIG:

    rule artifact_detection:
        input:
            get_artifact_detection_input_paths,
        output:
            directory(
                ArtifactDetectionStep.get_output_filepaths(
                    OUTPUT_PATH, "{session_name}", "{shank_id}"
                )
            ),
        params:
            detection_kwargs=PIPELINE_CONFIG["artifact_detection"],
        run:
            ArtifactDetectionStep(
                session_name=wildcards.session_name,
                session_names=SESSION_NAMES,
                shank_id=wildcards.shank_id,
                config_path=config["config_path"],
                output_path=OUTPUT_PATH,
            ).run()
