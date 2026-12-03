from pathlib import Path

from spikesorted.cli import main


def run_spikesorted(
    recordings: list[tuple[str | Path, str] | Path | str] | Path | str,
    config_path: str | Path,
    output_path: str | Path,
    until: str | None = None,
    dry_run: bool = False,
    n_jobs: int = 1,
) -> int:
    """Run the pipeline on saved recordings.

    Pass a list of paths or ``(path, session_name)`` tuples, one per session.
    For a bare path, the session name is inferred from its single ``ses-``
    path component. Use a tuple when the name cannot be inferred.

    Each path points to a supported raw recording, SpikeInterface metadata,
    or a saved SpikeInterface recording folder.

    To use custom SpikeInterface recording objects, first dump their metadata
    to disk with ``recording.dump_to_json(...)`` and pass that file's path.
    This requires ``recording.check_serializability("json")`` to be True.
    Otherwise, save the data with ``recording.save(...)`` and pass the saved
    folder. See the concatenated-recording example below.

    Parameters
    ----------
    recordings
        Paths or pairs of recording path and session name. Paths may point to SpikeGLX
        or Open Ephys recordings, SpikeInterface JSON/pickle metadata, or
        saved SpikeInterface recording folders.
    config_path
        Path to the pipeline YAML configuration.
    output_path
        The subject folder where outputs are written.
    until
        Run all enabled pipeline steps up to and including this step, even
        when they are independent branches. For example, ``artifact_detection``
        includes ``raw_data_quality_metrics`` when configured. None runs the
        complete workflow.

        ``bad_channel_detection`` runs detection for each session and shank.
        With ``combine_sessions`` enabled in the config, it also runs
        ``bad_channel_union`` to combine the bad-channel lists across sessions
        for each shank. This does not concatenate the recordings;
        that happens in ``combine_sessions``, after preprocessing.

    dry_run
        Whether to list the jobs without executing them.
    n_jobs
        Number of Snakemake cores and SpikeInterface workers. Defaults to 1.

    Returns
    -------
    exit_code
        Snakemake's exit code, with zero indicating success.

    Examples
    --------
    >>> from pathlib import Path
    >>> import spikeinterface.full as si
    >>> from spikesorted import run_spikesorted

    >>> recording_1 = si.read_spikeglx("/data/recording1", stream_id="imec0.ap")
    >>> recording_2 = si.read_spikeglx("/data/recording2", stream_id="imec0.ap")

    >>> concat_recording = si.concatenate_recordings([recording_1, recording_2])

    >>> metadata_path = Path("/data/concatenated_recording.json")
    >>> concat_recording.dump_to_json(metadata_path, include_properties=True)

    >>> run_spikesorted(
    ...     recordings=[(metadata_path, "concat-session")],
    ...     config_path="config.yaml",
    ...     output_path="/derivatives/sub-001",
    ...     until="preprocessing",
    ...     dry_run=True,
    ... )
    """
    if not isinstance(recordings, list):
        recordings = [recordings]

    session_arguments = []
    for recording_entry in recordings:
        if isinstance(recording_entry, (str, Path)):
            session_arguments.append(str(recording_entry))
        else:
            recording_path, session_name = recording_entry
            session_arguments.append(f"{session_name}={Path(recording_path)}")

    arguments = ["--sessions", *session_arguments]

    arguments.extend(["--config", str(config_path), "--output", str(output_path)])
    arguments.extend(["--cores", str(n_jobs)])

    if until:
        arguments.extend(["--until", until])

    if dry_run:
        arguments.append("--dry-run")

    return main(arguments)
