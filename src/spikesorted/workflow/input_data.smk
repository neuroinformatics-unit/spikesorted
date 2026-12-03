"""Input data: the first step, run once per session shank.

Opens the recording path given for the session with ``load_recording``
(SpikeGLX, Open Ephys or a SpikeInterface dump) and writes two files to
``<session>/ephys/shank-<id>/input_data/``:

- ``recording.json``: the shank's recording as a SpikeInterface JSON dump.
  It points at the original data files and selects the shank's channels;
  no data is copied. Every later step loads its recording from this file.
- ``recording_info.yaml``: a short, readable summary of the recording (the
  path it was loaded from, sampling frequency, number of samples, channel IDs
  and a fingerprint of the data), for checking by hand which recording a
  session was built from. No step reads it.

The job reruns when the session's recording path changes or its data is
newer than these files, and everything downstream of the shank reruns with it.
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
        for output_filepath in InputDataStep.get_output_filepaths(
            OUTPUT_PATH, session_shank["session"], session_shank["shank"]
        ):
            target_paths.append(output_filepath.as_posix())

    return target_paths


rule input_data:
    input:
        lambda wildcards: config["sessions"][wildcards.session_name],
    output:
        InputDataStep.get_output_filepaths(
            OUTPUT_PATH, "{session_name}", "{shank_id}"
        ),
    run:
        InputDataStep(
            recording_path=config["sessions"][wildcards.session_name],
            session_name=wildcards.session_name,
            shank_id=wildcards.shank_id,
            output_path=OUTPUT_PATH,
        ).run()
