"""Command-line interface: run the spikesorted workflow with Snakemake."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from spikesorted.validation.config_validation import Config

import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

SNAKEFILE_PATH = Path(__file__).parent / "workflow" / "Snakefile"
DEFAULT_CONFIGS_PATH = Path(__file__).parent / "configs" / "defaults"

DEFAULT_PIPELINE_CONFIG_NAME = "np-standard-kilosort4.yaml"
DEFAULT_SLURM_CONFIG_NAME = "default-slurm.yaml"
DEFAULT_SWC_SLURM_CONFIG_NAME = "default-slurm-swc.yaml"

# Top-level options of a Snakemake profile, used to recognise a Slurm config.
SLURM_CONFIG_KEYS = (
    "executor",
    "jobs",
    "default-resources",
    "set-resources",
    "set-threads",
)

PIPELINE_STEP_NAMES = (
    "input_data",
    "bad_channel_detection",
    "bad_channel_union",
    "raw_data_quality_metrics",
    "artifact_detection",
    "preprocessing",
    "combine_sessions",
    "sorting",
    "postprocessing",
)

OTHER_COMMANDS_HELP = """\
other commands:
  spikesorted setup-project [--slurm] [--overwrite]
      Copy the pipeline config. Add --slurm for CPU jobs with GPU sorting.
  spikesorted setup-project-swc [--slurm] [--overwrite]
      Copy the pipeline config. Add --slurm for the SWC GPU profile.
  spikesorted print-step-names
      List the step names --until accepts.
  spikesorted show-complete-config
      Print the complete pipeline example as YAML.
  spikesorted status OUTPUT_PATH
      Show how the latest run in an output folder is going, or how it ended.
  spikesorted show-last-run STEP [--output-path OUTPUT_PATH]
      Print the step's logs from the latest pipeline run.
  spikesorted show-log SLURM_JOB_ID
      Print a Slurm job's log so far.
  spikesorted show-error SLURM_JOB_ID
      Print the error from a failed Slurm job's log.
"""


def main(argv: list[str] | None = None) -> int:
    """Run the pipeline, or one of the other commands, from the command line.

    Parameters
    ----------
    argv
        Command-line arguments, or None to read them from ``sys.argv``.

    Returns
    -------
    exit_code
        The exit code of the command that was run.

    Examples
    --------
    .. code-block:: console

        spikesorted --sessions ses-001=/data/ses-001/recording \\
            --config-path config.yaml --output-path /derivatives/sub-001

    Omit ``--config-path`` to find the pipeline config in the current folder:

    .. code-block:: console

        spikesorted --sessions ses-001=/data/ses-001/recording \\
            --output-path /derivatives/sub-001
    """
    if argv is None:
        arguments = sys.argv[1:]
    else:
        arguments = argv

    commands = {
        "setup-project": _run_setup_project_command,
        "setup-project-swc": _run_setup_project_swc_command,
        "print-step-names": _run_print_step_names_command,
        "show-complete-config": _run_show_complete_config_command,
        "status": _run_status_command,
        "show-last-run": _run_show_last_run_command,
        "show-log": _run_show_log_command,
        "show-error": _run_show_error_command,
    }
    if len(arguments) > 0 and arguments[0] in commands:
        run_command = commands[arguments[0]]
        return run_command(arguments[1:])

    return _run_pipeline_command(arguments)


# --------------------------------------------------------------------------------------
# Pipeline command
# --------------------------------------------------------------------------------------


def _run_pipeline_command(arguments: list[str]) -> int:
    """Run the Snakemake workflow locally or on Slurm.

    Parameters
    ----------
    arguments
        The command-line arguments.

    Returns
    -------
    exit_code
        Snakemake's exit code, or the exit code of ``sbatch`` with ``--sbatch``.
    """
    parser = _build_pipeline_parser()
    cli_arguments = parser.parse_args(arguments)
    if cli_arguments.sbatch and cli_arguments.slurm is None:
        cli_arguments.slurm = True
        arguments = [*arguments, "--slurm"]

    # Defer heavy imports until arguments are parsed, so basic calls like
    # --help do not wait for the scientific libraries to import.
    from spikesorted.steps.sorting.sorter_installation import ensure_sorter_installed
    from spikesorted.utils.utils import load_pipeline_config

    output_path = cli_arguments.output_path.absolute()

    config_path, slurm_path = _get_config_paths(parser, cli_arguments)

    # Validate the config and arguments before writing or submitting anything.
    pipeline_config = load_pipeline_config(config_path)

    _validate_until_steps(parser, cli_arguments.until or [], pipeline_config)

    recording_paths = _get_recording_paths(parser, cli_arguments.sessions)

    run_id = os.environ.get("SPIKESORTED_RUN_ID") or datetime.now().strftime(
        "%Y-%m-%d_%H-%M-%S_%f"
    )
    run_folder = output_path / "logs" / run_id
    if cli_arguments.sbatch and slurm_path is not None:
        return _submit_with_sbatch(arguments, run_folder, slurm_path)

    if not cli_arguments.dry_run:
        print("Running spikesorted...")

        # Check or install the sorter on this machine, before any job runs.
        ensure_sorter_installed(pipeline_config["sorting"]["sorter"])

    snakemake_command = _build_snakemake_command(
        cli_arguments,
        output_path,
        config_path,
        slurm_path,
        recording_paths,
        pipeline_config,
    )

    if cli_arguments.dry_run:
        return subprocess.run(snakemake_command, check=False).returncode

    run_folder.mkdir(parents=True, exist_ok=True)
    if slurm_path is not None:
        snakemake_command.extend(["--slurm-logdir", str(run_folder / "slurm")])

    return _run_snakemake(snakemake_command, output_path, run_folder / "pipeline.log")


def _build_pipeline_parser() -> argparse.ArgumentParser:
    """Return the parser for the command that runs the pipeline.

    Returns
    -------
    parser
        The parser, whose help also lists the other commands.
    """
    parser = argparse.ArgumentParser(
        prog="spikesorted",
        description=(
            "Run the spikesorted pipeline on one subject's sessions.\n\n"
            "Jobs run locally by default. Use --slurm to run on the cluster."
        ),
        epilog=OTHER_COMMANDS_HELP,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--sessions",
        nargs="+",
        required=True,
        metavar="NAME=PATH",
        help=(
            "Recordings to process, as NAME=PATH. PATH is a SpikeGLX or Open "
            "Ephys recording, or a SpikeInterface .json/.pkl dump or saved "
            "folder. NAME can be omitted when exactly one path component "
            "starts with 'ses-'; a filename's suffix is removed."
        ),
    )
    parser.add_argument(
        "--stream-name",
        help=(
            "Recording stream name, applied to all sessions. By default, use "
            "the SpikeGLX AP stream or a unique Open Ephys stream ending in -AP. "
            "Other Open Ephys streams must be selected explicitly."
        ),
    )
    parser.add_argument(
        "--probe-path",
        type=Path,
        help=(
            "Probe file to attach to all sessions' recordings: a probeinterface "
            ".json or a .prb file. Use when the recording has no probe, e.g. "
            "Open Ephys recordings that are not Neuropixels."
        ),
    )
    parser.add_argument(
        "--config-path",
        type=Path,
        help=(
            "Path to the pipeline YAML config. If omitted, the current folder "
            "must contain exactly one pipeline config."
        ),
    )
    parser.add_argument(
        "--output-path",
        required=True,
        type=Path,
        help="The subject folder to write outputs to, e.g. derivatives/sub-001.",
    )
    parser.add_argument(
        "--slurm",
        nargs="?",
        const=True,
        metavar="PATH",
        help=(
            "Run on Slurm using the specified Snakemake profile. Without a path, "
            "look for exactly one Slurm YAML profile in the current folder."
        ),
    )
    parser.add_argument(
        "--until",
        nargs="+",
        choices=PIPELINE_STEP_NAMES,
        metavar="STEP",
        help=(
            "Run all enabled pipeline steps up to and including the latest "
            "requested step, e.g. preprocessing. "
            "Includes raw_data_quality_metrics when enabled and an earlier step. "
            "Stopping at bad_channel_detection includes bad_channel_union "
            "when combine_sessions is enabled."
        ),
    )
    parser.add_argument(
        "--n-jobs-local",
        type=int,
        default=1,
        help="Number of local CPU workers (default: 1). Ignored on Slurm.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="List the jobs that would run, without running them.",
    )
    parser.add_argument(
        "--rerun-incomplete",
        action="store_true",
        help="Rerun jobs whose outputs Snakemake marked as incomplete.",
    )
    parser.add_argument(
        "--sbatch",
        action="store_true",
        help=(
            "Submit this command as a Slurm batch job, so the pipeline is "
            "coordinated from a compute node rather than the node this command "
            "is run on. Implies --slurm. The coordinator uses the profile's "
            "default partition and runtime."
        ),
    )

    return parser


def _build_snakemake_command(
    cli_arguments: argparse.Namespace,
    output_path: Path,
    config_path: Path,
    slurm_path: str | None,
    recording_paths: dict[str, str],
    pipeline_config: Config,
) -> list[str]:
    """Return the Snakemake command that runs the workflow.

    Parameters
    ----------
    cli_arguments
        The parsed command-line arguments.
    output_path
        The subject folder, absolute.
    config_path
        Absolute path to the pipeline config.
    slurm_path
        The Slurm config, or None to run locally.
    recording_paths
        Session name to its absolute recording path.
    pipeline_config
        The loaded pipeline configuration.

    Returns
    -------
    snakemake_command
        The command and its arguments.
    """
    execution_config = _get_execution_config(cli_arguments, slurm_path)

    snakemake_command = [
        sys.executable,
        "-u",
        "-m",
        "snakemake",
        "--snakefile",
        str(SNAKEFILE_PATH),
        "--config",
        f"output_path={output_path.as_posix()}",
        f"config_path={config_path.as_posix()}",
        f"sessions={json.dumps(recording_paths)}",
        *execution_config,
        "--directory",
        str(output_path),
        # The default file backend names a metadata file after each output's
        # full path, which goes over the Windows path-length limit.
        "--persistence-backend",
        "db",
    ]
    if slurm_path is not None:
        snakemake_command.extend(["--executor", "slurm", "--profile", slurm_path])
        # Keep the logs of jobs that succeed, so show-log can still read them.
        snakemake_command.append("--slurm-keep-successful-logs")
    else:
        snakemake_command.extend(["--cores", str(cli_arguments.n_jobs_local)])

    if cli_arguments.dry_run:
        snakemake_command.append("--dry-run")

    if cli_arguments.rerun_incomplete:
        snakemake_command.append("--rerun-incomplete")

    if cli_arguments.until:
        until_steps = _get_until_steps(cli_arguments.until, pipeline_config)
        snakemake_command.extend(["--until", *until_steps])

    return snakemake_command


def _run_logged_command(command: list[str], log_path: Path) -> int:
    """Stream Snakemake output to the terminal and append it to the run log.

    Parameters
    ----------
    command
        Snakemake command and arguments.
    log_path
        Pipeline log shared by all attempts in this invocation.

    Returns
    -------
    exit_code
        The command's exit code.
    """
    with (
        log_path.open("a", encoding="utf-8", buffering=1) as log_file,
        subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            errors="replace",
        ) as process,
    ):
        assert process.stdout is not None
        for line in process.stdout:
            log_file.write(line)
            print(line, end="", file=sys.stderr, flush=True)
        return process.wait()


def _run_snakemake(
    snakemake_command: list[str], output_path: Path, log_path: Path
) -> int:
    """Run Snakemake, removing a leftover lock and retrying when one blocks it.

    A run that is killed leaves the output folder locked, and Snakemake then
    refuses to start. When the run's log records this, the folder is unlocked
    and the command is run once more. A lock held by a run that is still
    active is removed too, so users must not start two runs on one output
    folder.

    Parameters
    ----------
    snakemake_command
        The Snakemake command and its arguments.
    output_path
        The subject folder, absolute.
    log_path
        The visible pipeline log for this invocation.

    Returns
    -------
    exit_code
        Snakemake's exit code, from the second run when the command was
        retried.
    """
    exit_code = _run_logged_command(snakemake_command, log_path)
    if exit_code == 0:
        return exit_code

    with log_path.open(encoding="utf-8") as log_file:
        if not any(line.strip() == "LockException:" for line in log_file):
            return exit_code

    message = (
        f"spikesorted caught a LockException for {output_path}.\n"
        "Attempting to unlock the folder and retry the pipeline..."
    )
    if sys.stderr.isatty():
        message = f"\x1b[33m{message}\x1b[0m"
    print(f"\n{message}\n", file=sys.stderr, flush=True)

    unlock_command = [*snakemake_command, "--unlock"]
    unlock_exit_code = _run_logged_command(unlock_command, log_path)
    if unlock_exit_code != 0:
        return exit_code

    from spikesorted.run_status import RETRY_MESSAGE

    print(RETRY_MESSAGE, file=sys.stderr, flush=True)
    with log_path.open("a", encoding="utf-8") as log_file:
        print(RETRY_MESSAGE, file=log_file)
    return _run_logged_command(snakemake_command, log_path)


def _submit_with_sbatch(arguments: list[str], run_folder: Path, slurm_path: str) -> int:
    """Submit the spikesorted command as a Slurm batch job.

    The job runs the same command without ``--sbatch``, using this Python
    environment and starting in the current folder. Its log is written with
    the logs of the jobs it submits, where ``show-log`` and ``show-error``
    find it by the job's Slurm ID.

    Parameters
    ----------
    arguments
        The command-line arguments, including ``--sbatch``.
    run_folder
        Log folder shared by the coordinator and its jobs.
    slurm_path
        The Slurm config, whose default partition and runtime the job
        requests.

    Returns
    -------
    exit_code
        The exit code of ``sbatch``.
    """
    job_arguments = []
    for argument in arguments:
        # argparse also accepts abbreviations such as --sb. One left in the
        # job's command would make the job submit itself again.
        is_sbatch_flag = len(argument) >= 4 and "--sbatch".startswith(argument)
        if not is_sbatch_flag:
            job_arguments.append(argument)

    job_command = shlex.join(
        [
            "env",
            f"SPIKESORTED_RUN_ID={run_folder.name}",
            sys.executable,
            "-m",
            "spikesorted.cli",
            *job_arguments,
        ]
    )

    # Slurm does not create the log's folder, and the job fails without it.
    coordinator_logs_path = run_folder / "slurm" / "coordinator"
    coordinator_logs_path.mkdir(parents=True, exist_ok=True)

    sbatch_command = [
        "sbatch",
        "--output",
        str(coordinator_logs_path / "%j.log"),
        *_get_coordinator_sbatch_options(slurm_path),
        "--wrap",
        job_command,
    ]

    return subprocess.run(sbatch_command, check=False).returncode


def _get_coordinator_sbatch_options(slurm_path: str) -> list[str]:
    """Return the ``sbatch`` options for the coordinator job from a Slurm config.

    The coordinator only submits and watches jobs, so it takes the partition
    and runtime of the config's ``default-resources`` and not their GPU,
    CPU or memory requests.

    Parameters
    ----------
    slurm_path
        The Slurm config. Only a YAML file with a ``default-resources``
        mapping is read, a profile given by name gives no options.

    Returns
    -------
    sbatch_options
        ``--partition`` and ``--time`` with their values, each included
        only when set in the config.
    """
    import yaml

    if not Path(slurm_path).is_file():
        return []

    with Path(slurm_path).open(encoding="utf-8") as file:
        default_resources = yaml.safe_load(file).get("default-resources", {})

    if not isinstance(default_resources, dict):
        return []

    sbatch_options = []

    if "slurm_partition" in default_resources:
        slurm_partition = default_resources["slurm_partition"]
        sbatch_options.extend(["--partition", str(slurm_partition)])

    # Snakemake also accepts a runtime such as "1d", which sbatch does not.
    runtime_minutes = default_resources.get("runtime")
    if isinstance(runtime_minutes, int):
        sbatch_options.extend(["--time", str(runtime_minutes)])

    return sbatch_options


# --------------------------------------------------------------------------------------
# Pipeline command: configs, sessions and --until
# --------------------------------------------------------------------------------------


def _get_config_paths(
    parser: argparse.ArgumentParser, cli_arguments: argparse.Namespace
) -> tuple[Path, str | None]:
    """Return the pipeline and Slurm config paths, passed or found.

    Parameters
    ----------
    parser
        The CLI parser, used to report an argument error.
    cli_arguments
        The parsed command-line arguments.

    Returns
    -------
    config_path
        Absolute path to the pipeline config.
    slurm_path
        The Slurm config, or None to run locally.
    """
    config_path = cli_arguments.config_path
    slurm_path = cli_arguments.slurm
    if config_path is not None and slurm_path is not True:
        return config_path.absolute(), slurm_path

    folder_path = Path.cwd()
    pipeline_config_paths, slurm_config_paths = _sort_yaml_configs(folder_path)

    if config_path is None:
        if not pipeline_config_paths:
            parser.error(
                f"No pipeline config found in {folder_path}. Copy the default "
                "there with spikesorted setup-project, or pass --config-path."
            )

        if len(pipeline_config_paths) > 1:
            pipeline_config_names = [path.name for path in pipeline_config_paths]
            parser.error(
                f"Found {len(pipeline_config_paths)} pipeline configs in "
                f"{folder_path}: {', '.join(pipeline_config_names)}. Keep only one "
                "there, or pass --config-path."
            )

        config_path = pipeline_config_paths[0]

    if slurm_path is True:
        if not slurm_config_paths:
            parser.error(f"No Slurm profile found in {folder_path}. Pass --slurm PATH.")

        if len(slurm_config_paths) > 1:
            slurm_config_names = [path.name for path in slurm_config_paths]
            parser.error(
                f"Found {len(slurm_config_paths)} Slurm configs in {folder_path}: "
                f"{', '.join(slurm_config_names)}. Keep only one there, or pass "
                "--slurm PATH."
            )

        slurm_path = str(slurm_config_paths[0])

    return config_path.absolute(), slurm_path


def _sort_yaml_configs(folder_path: Path) -> tuple[list[Path], list[Path]]:
    """Sort a folder's YAML files into pipeline configs and Slurm configs.

    Each ``.yaml`` or ``.yml`` file directly in the folder is read. A file with
    a pipeline step section, such as ``preprocessing``, is a pipeline config.
    A file with a Snakemake profile option, such as ``executor``, is a Slurm
    config. Other YAML files are ignored.

    Parameters
    ----------
    folder_path
        The folder to search, absolute.

    Returns
    -------
    pipeline_config_paths
        The pipeline configs found.
    slurm_config_paths
        The Slurm configs found.
    """
    import yaml

    from spikesorted.validation.config_validation import Config

    pipeline_config_keys = Config.__annotations__.keys()

    yaml_paths = sorted([*folder_path.glob("*.yaml"), *folder_path.glob("*.yml")])

    pipeline_config_paths = []
    slurm_config_paths = []

    for yaml_path in yaml_paths:
        with yaml_path.open(encoding="utf-8") as file:
            yaml_contents = yaml.safe_load(file)

        if not isinstance(yaml_contents, dict):
            continue

        if len(yaml_contents.keys() & pipeline_config_keys) > 0:
            pipeline_config_paths.append(yaml_path)
        elif len(yaml_contents.keys() & SLURM_CONFIG_KEYS) > 0:
            slurm_config_paths.append(yaml_path)

    return pipeline_config_paths, slurm_config_paths


def _get_recording_paths(
    parser: argparse.ArgumentParser, session_arguments: list[str]
) -> dict[str, str]:
    """Return each session's recording path from the ``--sessions`` values.

    Parameters
    ----------
    parser
        The CLI parser, used to report an argument error.
    session_arguments
        The ``--sessions`` values.

    Returns
    -------
    recording_paths
        Session name to its absolute recording path, with forward slashes.
    """
    recording_paths = {}
    for session_argument in session_arguments:
        session_name, recording_path = _parse_session_argument(parser, session_argument)

        if session_name in recording_paths:
            parser.error(
                f"Session names must be unique, but {session_name} is given "
                "more than once."
            )

        recording_paths[session_name] = recording_path.as_posix()

    return recording_paths


def _parse_session_argument(
    parser: argparse.ArgumentParser, session_argument: str
) -> tuple[str, Path]:
    """Return the session name and recording path from one ``--sessions`` value.

    Two modes are supported. Either, the session name is passed explicitly
    e.g. my_session_name=C:/data/...

    Otherwise, the session name is inferred from a path component with the
    `ses-` key, in NeuroBlueprint style. A filename's suffix is removed.

    Parameters
    ----------
    parser
        The CLI parser, used to report an argument error.
    session_argument
        A ``NAME=PATH`` value, or a path containing exactly one component whose
        name starts with ``ses-``, which is then used as the session name.

    Returns
    -------
    session_name_and_path
        The session name and the absolute recording path.
    """
    if "=" in session_argument:
        session_name, named_recording_path = session_argument.split("=", 1)
        return session_name, Path(named_recording_path).absolute()

    recording_path = Path(session_argument).absolute()

    session_names = []
    for name in recording_path.parts:
        if name.startswith("ses-"):
            if name == recording_path.name and recording_path.is_file():
                name = recording_path.stem

            session_names.append(name)

    if len(session_names) != 1:
        parser.error(
            f"Cannot take a session name from {session_argument}. Exactly one "
            f"part of the path must start with 'ses-', but {len(session_names)} "
            "parts do. Pass the session as NAME=PATH instead."
        )

    return session_names[0], recording_path


def _validate_until_steps(
    parser: argparse.ArgumentParser,
    step_names: list[str],
    pipeline_config: Config,
) -> None:
    """Check that the requested stopping steps are enabled in the config.

    Snakemake performs these checks, but the error messages are confusing.

    Parameters
    ----------
    parser
        The CLI parser, used to report an argument error.
    step_names
        Steps requested through ``--until``.
    pipeline_config
        The loaded pipeline configuration.
    """
    for step_name in step_names:
        if step_name == "input_data":
            continue

        required_sections = [step_name]
        if step_name == "bad_channel_union":
            required_sections = ["bad_channel_detection", "combine_sessions"]

        for section_name in required_sections:
            if section_name not in pipeline_config:
                parser.error(
                    f"Cannot stop at '{step_name}' with --until: your config has "
                    f"no '{section_name}' section, so the step is not enabled. "
                    "Add the section, or choose an enabled step."
                )


def _get_until_steps(step_names: list[str], pipeline_config: Config) -> list[str]:
    """Return the steps to pass to Snakemake's ``--until``.

    Parameters
    ----------
    step_names
        Validated, nonempty list of steps requested through ``--until``.
    pipeline_config
        The loaded pipeline configuration.

    Returns
    -------
    until_steps
        Requested steps, with raw data quality metrics included when enabled
        and earlier, and bad channel detection replaced by the union when
        sessions are combined.
    """
    combine_sessions = "combine_sessions" in pipeline_config

    until_steps = []
    for step_name in _include_raw_data_quality_metrics(step_names, pipeline_config):
        if combine_sessions and step_name == "bad_channel_detection":
            step_name = "bad_channel_union"

        until_steps.append(step_name)

    return until_steps


def _include_raw_data_quality_metrics(
    step_names: list[str], pipeline_config: Config
) -> list[str]:
    """Include enabled raw data quality metrics when stopping at a later step.

    Parameters
    ----------
    step_names
        Validated, nonempty list of steps requested through ``--until``.
    pipeline_config
        The loaded pipeline configuration.

    Returns
    -------
    until_steps
        Requested steps, plus raw data quality metrics when enabled and earlier
        than the latest requested step.
    """
    until_steps = list(step_names)
    last_step_index = max(PIPELINE_STEP_NAMES.index(name) for name in step_names)
    if (
        "raw_data_quality_metrics" in pipeline_config
        and "raw_data_quality_metrics" not in until_steps
        and last_step_index > PIPELINE_STEP_NAMES.index("raw_data_quality_metrics")
    ):
        until_steps.append("raw_data_quality_metrics")

    return until_steps


def _get_execution_config(
    cli_arguments: argparse.Namespace, slurm_path: str | None
) -> list[str]:
    """Return the optional ``NAME=VALUE`` entries of the workflow's config.

    Parameters
    ----------
    cli_arguments
        The parsed command-line arguments.
    slurm_path
        The Slurm config, or None to run locally.

    Returns
    -------
    execution_config
        The stream name and probe file when given, the local worker count
        for local runs, and the latest ``--until`` step, which limits the
        recording checks to the steps that will run.
    """
    execution_config = []
    if cli_arguments.stream_name is not None:
        execution_config.append(f"stream_name={cli_arguments.stream_name}")
    if cli_arguments.probe_path is not None:
        probe_path = cli_arguments.probe_path.absolute()
        execution_config.append(f"probe_path={probe_path.as_posix()}")
    if slurm_path is None:
        execution_config.append(f"n_jobs_local={cli_arguments.n_jobs_local}")

    if cli_arguments.until:
        last_step_index = max(
            PIPELINE_STEP_NAMES.index(name) for name in cli_arguments.until
        )
        execution_config.append(f"last_step={PIPELINE_STEP_NAMES[last_step_index]}")

    return execution_config


# --------------------------------------------------------------------------------------
# Other commands
# --------------------------------------------------------------------------------------


def _run_setup_project_command(setup_arguments: list[str]) -> int:
    """Copy the pipeline config and optionally the default Slurm profile.

    The pipeline can then be run from that folder without ``--config-path``.
    The Slurm config runs jobs on the ``cpu`` partition and sorting on the
    ``gpu`` partition.

    Parameters
    ----------
    setup_arguments
        The command-line arguments after ``setup-project``.

    Returns
    -------
    exit_code
        Zero once the configs are copied.

    Examples
    --------
    .. code-block:: console

        spikesorted setup-project
    """
    return _copy_default_configs(
        setup_arguments, "setup-project", DEFAULT_SLURM_CONFIG_NAME
    )


def _run_setup_project_swc_command(setup_arguments: list[str]) -> int:
    """Copy the pipeline config and optionally the SWC Slurm profile.

    They are copied into the current folder, like ``setup-project``.

    Parameters
    ----------
    setup_arguments
        The command-line arguments after ``setup-project-swc``.

    Returns
    -------
    exit_code
        Zero once the configs are copied.

    Examples
    --------
    .. code-block:: console

        spikesorted setup-project-swc --slurm
    """
    return _copy_default_configs(
        setup_arguments, "setup-project-swc", DEFAULT_SWC_SLURM_CONFIG_NAME
    )


def _copy_default_configs(
    setup_arguments: list[str], command_name: str, slurm_config_name: str
) -> int:
    """Copy the pipeline config and, with ``--slurm``, the selected Slurm profile.

    Pass ``--overwrite`` to replace existing files with the same names.

    Parameters
    ----------
    setup_arguments
        The command-line arguments after the command's name.
    command_name
        The command's name, e.g. ``setup-project``.
    slurm_config_name
        File name of the default Slurm config to copy.

    Returns
    -------
    exit_code
        Zero once the configs are copied.
    """
    setup_parser = argparse.ArgumentParser(
        prog=f"spikesorted {command_name}",
        description=f"Copy {DEFAULT_PIPELINE_CONFIG_NAME} into the current folder.",
    )
    setup_parser.add_argument(
        "--slurm",
        action="store_true",
        help=f"Also copy {slurm_config_name} into the current folder.",
    )
    setup_parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Replace existing copies of the selected configs.",
    )
    setup_options = setup_parser.parse_args(setup_arguments)

    project_path = Path.cwd()
    default_config_paths = [DEFAULT_CONFIGS_PATH / DEFAULT_PIPELINE_CONFIG_NAME]
    if setup_options.slurm:
        default_config_paths.append(DEFAULT_CONFIGS_PATH / slurm_config_name)

    existing_config_names = []
    for default_config_path in default_config_paths:
        if (project_path / default_config_path.name).exists():
            existing_config_names.append(default_config_path.name)

    if existing_config_names and not setup_options.overwrite:
        setup_parser.error(
            f"These files already exist in {project_path}: "
            f"{', '.join(existing_config_names)}. Pass --overwrite to replace them."
        )

    for default_config_path in default_config_paths:
        shutil.copyfile(default_config_path, project_path / default_config_path.name)
        print(f"Copied {default_config_path.name} to {project_path}")

    return 0


def _run_show_complete_config_command(arguments: list[str]) -> int:
    """Print the example YAML with its comments and formatting intact.

    Parameters
    ----------
    arguments
        Arguments after ``show-complete-config``.

    Returns
    -------
    exit_code
        Zero once the example is printed.
    """
    parser = argparse.ArgumentParser(
        prog="spikesorted show-complete-config",
        description="Print the complete pipeline example as YAML.",
    )
    parser.parse_args(arguments)

    filename = "complete_pipepline.yaml"
    example_path = Path(__file__).parents[2] / "examples" / filename
    if not example_path.is_file():
        example_path = Path(sys.prefix) / "share" / "spikesorted" / filename

    print(example_path.read_text(encoding="utf-8"), end="")
    return 0


def _run_print_step_names_command(print_arguments: list[str]) -> int:
    """Print the pipeline's step names, in the order the steps run.

    These are the names ``--until`` accepts.

    Parameters
    ----------
    print_arguments
        The command-line arguments after ``print-step-names``.

    Returns
    -------
    exit_code
        Zero once the names are printed.

    Examples
    --------
    .. code-block:: console

        spikesorted print-step-names
    """
    print_parser = argparse.ArgumentParser(
        prog="spikesorted print-step-names",
        description="Print the pipeline's step names, in the order the steps run.",
    )
    print_parser.parse_args(print_arguments)

    for step_name in PIPELINE_STEP_NAMES:
        print(step_name)

    return 0


def _run_status_command(status_arguments: list[str]) -> int:
    """Print the status of the latest pipeline run in a subject output folder.

    Reads the existing Snakemake logs, lock records and Slurm job states.
    Nothing in the output folder is changed.

    Parameters
    ----------
    status_arguments
        The command-line arguments after ``status``.

    Returns
    -------
    exit_code
        Zero, as inspecting a failed run is not itself a failure.

    Examples
    --------
    .. code-block:: console

        spikesorted status /derivatives/sub-001
        spikesorted status --output-path /derivatives/sub-001
    """
    from spikesorted.run_status import format_run_status, inspect_run_status

    status_parser = argparse.ArgumentParser(
        prog="spikesorted status", description="Inspect the latest pipeline run."
    )
    paths = status_parser.add_mutually_exclusive_group(required=True)
    paths.add_argument(
        "folder",
        nargs="?",
        metavar="OUTPUT_PATH",
        type=Path,
        help="Subject output folder.",
    )
    paths.add_argument("--output-path", type=Path, help="Subject output folder.")
    options = status_parser.parse_args(status_arguments)

    output_path = (options.folder or options.output_path).absolute()
    if not output_path.is_dir():
        status_parser.error(f"The output folder does not exist: {output_path}")

    report = inspect_run_status(output_path)
    print(format_run_status(report))

    return 0


def _run_show_last_run_command(arguments: list[str]) -> int:
    """Print a step's job logs from the latest pipeline invocation.

    Parameters
    ----------
    arguments
        Arguments after ``show-last-run``.

    Returns
    -------
    exit_code
        Zero once the logs are printed.
    """
    from spikesorted.run_status import find_last_run_log, legacy_step_logs, read_run_log

    parser = argparse.ArgumentParser(
        prog="spikesorted show-last-run",
        description="Print a step's logs for all sessions and shanks in the last run.",
    )
    parser.add_argument("step", choices=PIPELINE_STEP_NAMES)
    parser.add_argument(
        "--output-path",
        type=Path,
        default=Path.cwd(),
        help="Search this folder and its subfolders (default: current folder).",
    )
    options = parser.parse_args(arguments)
    search_path = options.output_path.absolute()
    log_path = find_last_run_log(search_path)
    if log_path is None:
        parser.error(f"No pipeline run found under {search_path}. Pass --output-path.")

    if log_path.name == "pipeline.log":
        rule_folder = log_path.parent / "slurm" / f"rule_{options.step}"
        job_logs = sorted(rule_folder.rglob("*.log"))
        if job_logs:
            for job_log in job_logs:
                _print_job_log(job_log)
            return 0

    run = read_run_log(log_path)
    jobs = [job for job in run.jobs.values() if job.rule == options.step]
    if not jobs:
        parser.error(f"No {options.step} job recorded in the latest run ({log_path}).")
    if not run.is_slurm:
        print("Local jobs share one pipeline log. Showing the full run.")
        _print_job_log(log_path)
        return 0

    legacy_logs = (
        legacy_step_logs(run, options.step) if log_path.name != "pipeline.log" else []
    )
    if not legacy_logs:
        parser.error(f"No {options.step} log available yet. Check {log_path}.")
    for job_log in legacy_logs:
        _print_job_log(job_log)
    return 0


def _print_job_log(log_path: Path) -> None:
    """Print a log with its path so users can identify the job.

    Parameters
    ----------
    log_path
        The log to display.
    """
    print(f"Log: {log_path}")
    print()
    with log_path.open(encoding="utf-8", errors="replace") as log_file:
        shutil.copyfileobj(log_file, sys.stdout)
    print()


def _run_show_log_command(show_log_arguments: list[str]) -> int:
    """Print a Slurm job's log as written so far.

    Use the Slurm job ID from ``spikesorted status`` or Snakemake's
    ``submitted with SLURM jobid`` message, for example to see what a
    running job has printed.

    Parameters
    ----------
    show_log_arguments
        The command-line arguments after ``show-log``.

    Returns
    -------
    exit_code
        Zero once the log is found and printed.

    Examples
    --------
    .. code-block:: console

        spikesorted show-log 4461771 --output-path /derivatives/sub-001
    """
    _, log_path = _find_slurm_log_from_arguments(
        show_log_arguments,
        command_name="show-log",
        description="Print a Slurm job's log as written so far.",
    )

    _print_job_log(log_path)

    return 0


def _run_show_error_command(show_error_arguments: list[str]) -> int:
    """Print the error from a failed Slurm job's log.

    Use the Slurm job ID from Snakemake's ``submitted with SLURM jobid`` or
    ``Error in rule`` messages. The job's log is found in the output folders
    at or below ``--output-path``, or the current folder when it is omitted, and
    its Python error is printed without the rest of the log.

    Parameters
    ----------
    show_error_arguments
        The command-line arguments after ``show-error``.

    Returns
    -------
    exit_code
        Zero once the log is found and reported.

    Examples
    --------
    .. code-block:: console

        spikesorted show-error 4461771 --output-path /derivatives/sub-001
    """
    from spikesorted.find_error import format_job_error, read_job_error

    slurm_job_id, log_path = _find_slurm_log_from_arguments(
        show_error_arguments,
        command_name="show-error",
        description="Report the error from a failed Slurm job's log.",
    )

    job_error = read_job_error(log_path)
    print(format_job_error(slurm_job_id, job_error))

    return 0


def _find_slurm_log_from_arguments(
    command_arguments: list[str], command_name: str, description: str
) -> tuple[str, Path]:
    """Parse a Slurm job ID and ``--output-path``, and find the job's log.

    Shared by the commands that read one Slurm job's log.

    Parameters
    ----------
    command_arguments
        The command-line arguments after the command's name.
    command_name
        The command's name, e.g. ``show-error``.
    description
        The command's description for ``--help``.

    Returns
    -------
    slurm_job_id
        The Slurm job ID.
    log_path
        The job's log.
    """
    from spikesorted.find_error import find_slurm_log

    command_parser = argparse.ArgumentParser(
        prog=f"spikesorted {command_name}", description=description
    )
    command_parser.add_argument(
        "slurm_job_id",
        metavar="SLURM_JOB_ID",
        help="Slurm job ID of the job, e.g. 4461771.",
    )
    command_parser.add_argument(
        "--output-path",
        type=Path,
        default=Path.cwd(),
        help=(
            "The output folder the job was run for, or any folder above it "
            "(default: the current folder)."
        ),
    )
    parsed_arguments = command_parser.parse_args(command_arguments)

    search_path = parsed_arguments.output_path.absolute()
    slurm_job_id = parsed_arguments.slurm_job_id

    log_path = find_slurm_log(search_path, slurm_job_id)
    if log_path is None:
        command_parser.error(
            f"No log found for Slurm job {slurm_job_id} at or below "
            f"{search_path}. Pass the pipeline output folder with --output-path "
            "to search that folder and its subfolders for logs. "
            "A job still waiting in the queue has no log yet."
        )

    return slurm_job_id, log_path


if __name__ == "__main__":
    sys.exit(main())
