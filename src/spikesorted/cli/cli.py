"""Dispatch CLI commands and run the spikesorted pipeline."""

from __future__ import annotations

import typing

if typing.TYPE_CHECKING:
    from spikesorted.validation import config_validation

import argparse
import datetime
import json
import os
import pathlib
import shlex
import subprocess
import sys

from spikesorted.cli import (
    setup_project,
    show_error,
    show_last_run,
    show_log,
    status,
)
from spikesorted.validation import rule_name_validation as rules

SNAKEFILE_PATH = pathlib.Path(__file__).parents[1] / "workflow" / "Snakefile"

# Top-level options of a Snakemake profile, used to recognise a Slurm config.
SLURM_CONFIG_KEYS = (
    "executor",
    "jobs",
    "default-resources",
    "set-resources",
    "set-threads",
)

PRINT_STEP_NAMES_NAME = "print-step-names"
PRINT_STEP_NAMES_HELP = f"""\
  spikesorted {PRINT_STEP_NAMES_NAME}
      List the step names --until accepts."""


def _print_step_names(print_arguments: list[str]) -> int:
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
        prog=f"spikesorted {PRINT_STEP_NAMES_NAME}",
        description="Print the pipeline's step names, in the order the steps run.",
    )
    print_parser.parse_args(print_arguments)

    for step_name in rules.PIPELINE_STEP_NAMES:
        print(step_name)

    return 0


SHOW_COMPLETE_CONFIG_NAME = "show-complete-config"
SHOW_COMPLETE_CONFIG_HELP = f"""\
  spikesorted {SHOW_COMPLETE_CONFIG_NAME}
      Print the complete pipeline example as YAML."""


def _show_complete_config(arguments: list[str]) -> int:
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
        prog=f"spikesorted {SHOW_COMPLETE_CONFIG_NAME}",
        description="Print the complete pipeline example as YAML.",
    )
    parser.parse_args(arguments)

    filename = "complete_pipepline.yaml"
    example_path = pathlib.Path(__file__).parents[3] / "examples" / filename
    if not example_path.is_file():
        example_path = pathlib.Path(sys.prefix) / "share" / "spikesorted" / filename

    print(example_path.read_text(encoding="utf-8"), end="")
    return 0


COMMAND_GROUPS = (
    (
        "other commands",
        (
            (setup_project.NAME, setup_project.HELP, setup_project.run),
            (setup_project.SWC_NAME, setup_project.SWC_HELP, setup_project.run_swc),
            (PRINT_STEP_NAMES_NAME, PRINT_STEP_NAMES_HELP, _print_step_names),
            (
                SHOW_COMPLETE_CONFIG_NAME,
                SHOW_COMPLETE_CONFIG_HELP,
                _show_complete_config,
            ),
        ),
    ),
    (
        "Run inspection (local and Slurm)",
        (
            (status.NAME, status.HELP, status.run),
            (show_last_run.NAME, show_last_run.HELP, show_last_run.run),
        ),
    ),
    (
        "Slurm job inspection (Slurm only)",
        (
            (show_log.NAME, show_log.HELP, show_log.run),
            (show_error.NAME, show_error.HELP, show_error.run),
        ),
    ),
)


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

    for _, commands in COMMAND_GROUPS:
        for name, _, run_command in commands:
            if arguments and arguments[0] == name:
                return run_command(arguments[1:])

    return _run_pipeline(arguments)


def _other_commands_help() -> str:
    """Collect each command's help under its group heading.

    Returns
    -------
    help_text
        The command list for the pipeline parser.
    """
    sections = []
    for heading, commands in COMMAND_GROUPS:
        lines = [f"{heading}:"]
        for _, help_text, _ in commands:
            lines.append(help_text)
        sections.append("\n".join(lines))

    return "\n\n".join(sections) + "\n"


def _run_pipeline(arguments: list[str]) -> int:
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
    from spikesorted.steps.sorting import sorter_installation
    from spikesorted.utils import utils

    output_path = cli_arguments.output_path.absolute()

    config_path, slurm_path = _get_config_paths(parser, cli_arguments)

    # Validate the config and arguments before writing or submitting anything.
    pipeline_config = utils.load_pipeline_config(config_path)

    _validate_until_steps(parser, cli_arguments.until or [], pipeline_config)

    recording_paths = _get_recording_paths(parser, cli_arguments.sessions)

    run_id = os.environ.get("SPIKESORTED_RUN_ID") or datetime.datetime.now().strftime(
        "%Y-%m-%d_%H-%M-%S_%f"
    )
    run_folder = output_path / "logs" / run_id
    if cli_arguments.sbatch and slurm_path is not None:
        return _submit_with_sbatch(arguments, run_folder, slurm_path)

    if not cli_arguments.dry_run:
        print("Running spikesorted...")

        # Check or install the sorter on this machine, before any job runs.
        sorter_installation.ensure_sorter_installed(
            pipeline_config["sorting"]["sorter"]
        )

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

    if slurm_path is not None:
        snakemake_command.extend(["--slurm-logdir", str(run_folder / "slurm")])

    return _run_snakemake(snakemake_command, output_path)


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
        epilog=_other_commands_help(),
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
        type=pathlib.Path,
        help=(
            "Probe file to attach to all sessions' recordings: a probeinterface "
            ".json or a .prb file. Use when the recording has no probe, e.g. "
            "Open Ephys recordings that are not Neuropixels."
        ),
    )
    parser.add_argument(
        "--config-path",
        type=pathlib.Path,
        help=(
            "Path to the pipeline YAML config. If omitted, the current folder "
            "must contain exactly one pipeline config."
        ),
    )
    parser.add_argument(
        "--output-path",
        required=True,
        type=pathlib.Path,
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
        choices=rules.PIPELINE_STEP_NAMES,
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
) -> tuple[str, pathlib.Path]:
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
        return session_name, pathlib.Path(named_recording_path).absolute()

    recording_path = pathlib.Path(session_argument).absolute()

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
    pipeline_config: config_validation.Config,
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


def _get_config_paths(
    parser: argparse.ArgumentParser, cli_arguments: argparse.Namespace
) -> tuple[pathlib.Path, str | None]:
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
    if isinstance(slurm_path, str):
        slurm_path = _get_slurm_profile_path(parser, slurm_path)

    if config_path is not None and slurm_path is not True:
        return config_path.absolute(), slurm_path

    folder_path = pathlib.Path.cwd()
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


def _get_slurm_profile_path(parser: argparse.ArgumentParser, slurm_path: str) -> str:
    """Return the absolute path of a Slurm profile passed with ``--slurm PATH``.

    Checked before anything is run or submitted, as a missing profile would
    otherwise only fail inside the job.

    Parameters
    ----------
    parser
        The CLI parser, used to report an argument error.
    slurm_path
        The path passed with ``--slurm``.

    Returns
    -------
    slurm_path
        Absolute path to the Slurm profile YAML file.
    """
    slurm_profile_path = pathlib.Path(slurm_path).absolute()

    if not slurm_profile_path.is_file():
        parser.error(
            f"The Slurm profile does not exist: {slurm_profile_path}. Pass the "
            "path to a Slurm YAML profile with --slurm PATH, or use --slurm "
            "alone to find one in the current folder."
        )

    return str(slurm_profile_path)


def _sort_yaml_configs(
    folder_path: pathlib.Path,
) -> tuple[list[pathlib.Path], list[pathlib.Path]]:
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

    from spikesorted.validation import config_validation

    pipeline_config_keys = config_validation.Config.__annotations__.keys()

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


def _build_snakemake_command(
    cli_arguments: argparse.Namespace,
    output_path: pathlib.Path,
    config_path: pathlib.Path,
    slurm_path: str | None,
    recording_paths: dict[str, str],
    pipeline_config: config_validation.Config,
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


def _run_snakemake(snakemake_command: list[str], output_path: pathlib.Path) -> int:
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

    Returns
    -------
    exit_code
        Snakemake's exit code, from the second run when the command was
        retried.
    """
    log_folder = output_path / ".snakemake" / "log"
    previous_logs = set(log_folder.glob("*.snakemake.log"))
    exit_code = subprocess.run(snakemake_command, check=False).returncode
    if exit_code == 0:
        return exit_code

    new_logs = set(log_folder.glob("*.snakemake.log")) - previous_logs
    if len(new_logs) != 1:
        return exit_code

    with new_logs.pop().open(encoding="utf-8", errors="replace") as log_file:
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
    unlock_exit_code = subprocess.run(unlock_command, check=False).returncode
    if unlock_exit_code != 0:
        return exit_code

    print("Folder unlocked. Retrying the pipeline...", file=sys.stderr, flush=True)
    return subprocess.run(snakemake_command, check=False).returncode


def _get_until_steps(
    step_names: list[str], pipeline_config: config_validation.Config
) -> list[str]:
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
    step_names: list[str], pipeline_config: config_validation.Config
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
    last_step_index = max(rules.PIPELINE_STEP_NAMES.index(name) for name in step_names)
    if (
        "raw_data_quality_metrics" in pipeline_config
        and "raw_data_quality_metrics" not in until_steps
        and last_step_index
        > rules.PIPELINE_STEP_NAMES.index("raw_data_quality_metrics")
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
            rules.PIPELINE_STEP_NAMES.index(name) for name in cli_arguments.until
        )
        execution_config.append(
            f"last_step={rules.PIPELINE_STEP_NAMES[last_step_index]}"
        )

    return execution_config


def _submit_with_sbatch(
    arguments: list[str], run_folder: pathlib.Path, slurm_path: str
) -> int:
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

    if not pathlib.Path(slurm_path).is_file():
        return []

    with pathlib.Path(slurm_path).open(encoding="utf-8") as file:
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
