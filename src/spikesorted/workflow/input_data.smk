"""Input data takes paths to SpikeInterface recordings
or metadata dumps on disk, splitting them by shank
and writing their metadata to the output path, as the first
step in the pipeline. This is a convenient way to handle splitting by shank.

Opens the recording path given for the session with ``recording_io.load_recording``
(SpikeGLX, Open Ephys or a SpikeInterface dump) and writes two files to
``<session>/ephys/shank-<id>/input_data/``:

- ``recording.json``: the shank's recording as a SpikeInterface JSON dump.
- ``recording_info.yaml``: a short, readable summary of the recording.
"""


def get_input_data_targets():
    """Return the requested input data outputs.

    Returns
    -------
    target_paths
        The output paths ``rule all`` requests for this step.
    """
    target_paths = []

    for session_shank in SESSION_SHANK_NAMES:
        for output_filepath in input_data_step.InputDataStep.get_output_filepaths(
            OUTPUT_PATH, session_shank["session"], session_shank["shank"]
        ):
            target_paths.append(output_filepath.as_posix())

    return target_paths


rule input_data:
    input:
        lambda wildcards: SESSION_RECORDING_PATHS[wildcards.session_name],
        probe_file=[config["probe_path"]] if config.get("probe_path") else [],
    output:
        input_data_step.InputDataStep.get_output_filepaths(
            OUTPUT_PATH, "{session_name}", "{shank_id}"
        ),
    params:
        stream_name=config.get("stream_name"),
        probe_path=config.get("probe_path"),
    threads: int(config.get("n_jobs_local", 1))
    run:
        si.set_global_job_kwargs(n_jobs=resources.get("cpus_per_task", threads))

        input_data_step.InputDataStep(
            recording_path=SESSION_RECORDING_PATHS[wildcards.session_name],
            session_name=wildcards.session_name,
            shank_id=wildcards.shank_id,
            output_path=OUTPUT_PATH,
            stream_name=params.stream_name,
            probe_path=params.probe_path,
        ).run()
