"""Bad-channel detection per session shank, and the union across sessions."""


def get_bad_channel_detection_targets():
    """Return the requested bad channel detection outputs.

    Returns
    -------
    target_paths
        The output paths ``rule all`` requests for this step.
    """
    target_paths = []

    combine_sessions = "combine_sessions" in PIPELINE_CONFIG

    if "bad_channel_detection" in PIPELINE_CONFIG:
        for session_shank in SESSION_SHANK_NAMES:
            for output_filepath in BadChannelDetectionStep.get_output_filepaths(
                OUTPUT_PATH, session_shank["session"], session_shank["shank"]
            ):
                target_paths.append(output_filepath.as_posix())

        if combine_sessions:
            for shank_id in SHANK_IDS:
                for output_filepath in BadChannelUnionStep.get_output_filepaths(
                    OUTPUT_PATH, shank_id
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
    for input_path in BadChannelDetectionStep.get_input_paths(
        OUTPUT_PATH, wildcards.session_name, wildcards.shank_id
    ):
        input_paths.append(input_path.as_posix())
    return input_paths


def get_bad_channel_union_input_paths(wildcards):
    """Return every session's bad-channel detection CSV for a union job.

    Parameters
    ----------
    wildcards
        The job's Snakemake wildcards.

    Returns
    -------
    input_paths
        One bad-channel detection CSV per session, for the job's shank.
    """
    input_paths = []
    for input_path in BadChannelUnionStep.get_input_paths(
        OUTPUT_PATH, SESSION_NAMES, wildcards.shank_id
    ):
        input_paths.append(input_path.as_posix())
    return input_paths


if "bad_channel_detection" in PIPELINE_CONFIG:

    rule bad_channel_detection:
        input:
            get_bad_channel_detection_input_paths,
        output:
            BadChannelDetectionStep.get_output_filepaths(
                OUTPUT_PATH, "{session_name}", "{shank_id}"
            ),
        params:
            detection_kwargs=PIPELINE_CONFIG["bad_channel_detection"],
        run:
            BadChannelDetectionStep(
                session_name=wildcards.session_name,
                shank_id=wildcards.shank_id,
                config_path=config["config_path"],
                output_path=OUTPUT_PATH,
            ).run()

    if "combine_sessions" in PIPELINE_CONFIG:

        # One job per shank, waiting for that shank in every session.
        rule bad_channel_union:
            input:
                get_bad_channel_union_input_paths,
            output:
                BadChannelUnionStep.get_output_filepaths(
                    OUTPUT_PATH, "{shank_id}"
                ),
            params:
                session_names=SESSION_NAMES,
            run:
                BadChannelUnionStep(
                    session_names=SESSION_NAMES,
                    shank_id=wildcards.shank_id,
                    output_path=OUTPUT_PATH,
                ).run()
