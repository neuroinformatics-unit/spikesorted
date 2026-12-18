import pathlib


def run_spikesorted(
    recordings: list[tuple[str | pathlib.Path, str] | pathlib.Path | str]
    | pathlib.Path
    | str,
    config_path: str | pathlib.Path | None,
    output_path: str | pathlib.Path,
    until: str | None = None,
    dry_run: bool = False,
    n_jobs_local: int = 1,
    slurm: bool | str | pathlib.Path = False,
    stream_name: str | None = None,
    probe_path: str | pathlib.Path | None = None,
    rerun_incomplete: bool = False,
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
        Path to the pipeline YAML configuration, or None to find it in the
        current folder.
    output_path
        The subject folder where outputs are written.
    until
        Run all enabled pipeline steps up to and including this step, even
        when they are independent branches. For example, ``artifact_detection``
        includes ``raw_data_quality_metrics`` when configured. None runs the
        complete workflow.

        ``bad_channel_detection`` runs detection for each session and shank.
        Use ``bad_channel_union`` to also combine the bad-channel lists across
        sessions when ``combine_sessions`` is enabled. This does not concatenate
        recordings; that happens in ``combine_sessions``, after preprocessing.

    dry_run
        Whether to list the jobs without executing them.
    n_jobs_local
        Number of local CPU workers. Defaults to 1. Ignored on Slurm.
    slurm
        False runs locally. True finds a single Slurm YAML profile in the
        current folder. Pass a profile path to select it explicitly.

    stream_name
        Recording stream name, applied to all sessions. None selects the SpikeGLX
        AP stream or a unique Open Ephys stream ending in ``-AP``. Other Open
        Ephys streams require an explicit name. Ignored for saved SI recordings.

    probe_path
        A probeinterface ``.json`` or ``.prb`` file to attach to all sessions'
        recordings. Use when the recordings have no probe, for example Open
        Ephys recordings that are not Neuropixels. None keeps the probe each
        recording was loaded with.
    rerun_incomplete
        Rerun jobs whose outputs Snakemake marked as incomplete.

    Returns
    -------
    exit_code
        Snakemake's exit code, with zero indicating success.

    Examples
    --------
    >>> from pathlib import Path
    >>> import spikeinterface as si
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

    >>> run_spikesorted(
    ...     recordings=[("/ceph/project/rawdata/ses-001", "ses-001")],
    ...     config_path="config.yaml",
    ...     output_path="/ceph/project/derivatives/sub-001",
    ...     slurm="examples/slurm_swc.yaml",
    ... )
    """
    if not isinstance(recordings, list):
        recordings = [recordings]

    session_arguments = []
    for recording_entry in recordings:
        if isinstance(recording_entry, (str, pathlib.Path)):
            session_arguments.append(str(recording_entry))
        else:
            recording_path, session_name = recording_entry
            session_arguments.append(f"{session_name}={pathlib.Path(recording_path)}")

    arguments = ["--sessions", *session_arguments]

    arguments.extend(["--output-path", str(output_path)])
    arguments.extend(["--n-jobs-local", str(n_jobs_local)])

    for option, value in (
        ("--config-path", config_path),
        ("--stream-name", stream_name),
        ("--probe-path", probe_path),
        ("--until", until),
    ):
        if value is not None:
            arguments.extend([option, str(value)])

    if slurm:
        arguments.append("--slurm")
        if slurm is not True:
            arguments.append(str(slurm))

    if dry_run:
        arguments.append("--dry-run")

    if rerun_incomplete:
        arguments.append("--rerun-incomplete")

    from spikesorted import cli

    return cli.main(arguments)


def setup_project(
    project_path: str | pathlib.Path | None = None,
    *,
    slurm: bool = False,
    overwrite: bool = False,
) -> int:
    """Copy the default pipeline config into a project folder.

    Parameters
    ----------
    project_path
        Existing project folder. Defaults to the current working directory.
    slurm
        Also copy the general Slurm profile.
    overwrite
        Replace existing config files. By default, keep local edits.

    Returns
    -------
    exit_code
        Zero when setup completes.

    Examples
    --------
    >>> import spikesorted

    >>> spikesorted.setup_project(project_path="/path/to/my-project")
    """
    from spikesorted.cli import setup_project as project_setup

    return project_setup.copy_default_configs(
        project_path,
        project_setup.DEFAULT_SLURM_CONFIG_NAME if slurm else None,
        overwrite,
    )


def setup_project_swc(
    project_path: str | pathlib.Path | None = None,
    *,
    slurm: bool = False,
    overwrite: bool = False,
) -> int:
    """Copy the default pipeline config and optionally the SWC Slurm profile.

    Parameters
    ----------
    project_path
        Existing project folder. Defaults to the current working directory.
    slurm
        Also copy the SWC Slurm profile.
    overwrite
        Replace existing config files. By default, keep local edits.

    Returns
    -------
    exit_code
        Zero when setup completes.

    Examples
    --------
    >>> import spikesorted

    >>> spikesorted.setup_project_swc(project_path="/ceph/my-project", slurm=True)
    """
    from spikesorted.cli import setup_project as project_setup

    return project_setup.copy_default_configs(
        project_path,
        project_setup.DEFAULT_SWC_SLURM_CONFIG_NAME if slurm else None,
        overwrite,
    )


def status(output_path: str | pathlib.Path) -> int:
    """Print the status of the latest pipeline run in a subject output folder.

    Works for local and Slurm runs. For unfinished Slurm runs, the report
    also includes available scheduler information. Nothing in the output
    folder is changed.

    Parameters
    ----------
    output_path
        The subject folder the pipeline was run for.

    Returns
    -------
    exit_code
        Zero once the status is printed.

    Examples
    --------
    >>> import spikesorted

    >>> spikesorted.status("/ceph/project/derivatives/sub-001")
    """
    from spikesorted import cli

    return cli.main(["status", "--output-path", str(output_path)])


def show_error(
    slurm_job_id: str | int, output_path: str | pathlib.Path | None = None
) -> int:
    """Print the error from a failed Slurm job's log.

    Use this when a run reports a failed Slurm job. The job's log is found
    and its Python error is printed without the rest of the log.

    Parameters
    ----------
    slurm_job_id
        The Slurm job ID of the failed job, as shown by ``status`` or in
        Snakemake's ``submitted with SLURM jobid`` message.
    output_path
        The subject folder the job was run for, or any folder above it.
        None searches from the current folder.

    Returns
    -------
    exit_code
        Zero once the log is found and reported.

    Examples
    --------
    >>> from spikesorted import show_error

    >>> show_error(4461771, output_path="/ceph/project/derivatives/sub-001")
    """
    arguments = ["show-error", str(slurm_job_id)]

    if output_path is not None:
        arguments.extend(["--output-path", str(output_path)])

    from spikesorted import cli

    return cli.main(arguments)


def show_last_run(step_name: str, output_path: str | pathlib.Path | None = None) -> int:
    """Print the requested step's logs from the latest pipeline run.

    Slurm runs show the step's job logs across sessions and shanks. Local
    runs show the full workflow log because local jobs share a log file.

    Parameters
    ----------
    step_name
        Pipeline step, such as ``sorting`` or ``postprocessing``.
    output_path
        Search this folder and its subfolders. Defaults to the current folder.

    Returns
    -------
    exit_code
        Zero once the logs are printed.

    Examples
    --------
    >>> import spikesorted
    >>> spikesorted.show_last_run("sorting", output_path="derivatives/sub-001")
    """
    from spikesorted import cli

    arguments = ["show-last-run", step_name]
    if output_path is not None:
        arguments.extend(["--output-path", str(output_path)])
    return cli.main(arguments)


def show_log(
    slurm_job_id: str | int, output_path: str | pathlib.Path | None = None
) -> int:
    """Print a Slurm job's log as written so far.

    Use this to see what a running or finished job has printed.

    Parameters
    ----------
    slurm_job_id
        The Slurm job ID, as shown by ``status`` or in Snakemake's
        ``submitted with SLURM jobid`` message.
    output_path
        The subject folder the job was run for, or any folder above it.
        None searches from the current folder.

    Returns
    -------
    exit_code
        Zero once the log is found and printed.

    Examples
    --------
    >>> from spikesorted import show_log

    >>> show_log(4461771, output_path="/ceph/project/derivatives/sub-001")
    """
    arguments = ["show-log", str(slurm_job_id)]

    if output_path is not None:
        arguments.extend(["--output-path", str(output_path)])

    from spikesorted import cli

    return cli.main(arguments)


def print_step_names() -> int:
    """Print the pipeline's step names, in the order the steps run.

    Use this to see the names ``until`` accepts in ``run_spikesorted``.

    Returns
    -------
    exit_code
        Zero once the names are printed.

    Examples
    --------
    >>> from spikesorted import print_step_names

    >>> print_step_names()
    """
    from spikesorted import cli

    return cli.main(["print-step-names"])
