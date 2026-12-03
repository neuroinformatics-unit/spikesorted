"""Command-line interface: run the spikesorted workflow with Snakemake."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from spikesorted.steps.sorting.sorter_installation import ensure_sorter_installed
from spikesorted.utils.utils import load_pipeline_config
from spikesorted.validation.config_validation import PipelineConfig
from spikesorted.validation.pipeline_validation import PIPELINE_STEP_NAMES

SNAKEFILE_PATH = Path(__file__).parent / "workflow" / "Snakefile"


def main(argv: list[str] | None = None) -> int:
    """Run the pipeline from the command line.

    Runs the Snakemake workflow on this machine, passing the sessions and
    config path as command-line arguments.

    Parameters
    ----------
    argv
        Command-line arguments, or None to read them from ``sys.argv``.

    Returns
    -------
    exit_code
        Snakemake's exit code.

    Examples
    --------
    .. code-block:: console

        spikesorted --sessions ses-001=/data/ses-001/recording \\
            --config config.yaml --output /derivatives/sub-001
    """
    parser = argparse.ArgumentParser(
        prog="spikesorted",
        description="Run the spikesorted pipeline on one subject's sessions.",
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
        "--config", required=True, type=Path, help="Path to the pipeline YAML config."
    )
    parser.add_argument(
        "--output",
        required=True,
        type=Path,
        help="The subject folder to write outputs to, e.g. derivatives/sub-001.",
    )
    parser.add_argument(
        "--cores",
        type=int,
        default=1,
        help="Number of Snakemake cores and SpikeInterface workers (default: 1).",
    )
    parser.add_argument(
        "--until",
        nargs="+",
        choices=PIPELINE_STEP_NAMES,
        metavar="STEP",
        help=(
            "Run all enabled pipeline steps up to and including the latest "
            "requested step, e.g. preprocessing. "
            "With combine_sessions enabled, bad_channel_detection also runs "
            "bad_channel_union to combine the bad-channel lists across sessions."
        ),
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="List the jobs that would run, without running them.",
    )
    cli_arguments = parser.parse_args(argv)

    config_path = cli_arguments.config.absolute()
    output_path = cli_arguments.output.absolute()

    # Validate the config before writing anything.
    pipeline_config = load_pipeline_config(config_path)

    _validate_until_steps(parser, cli_arguments.until or [], pipeline_config)

    # Check or install the sorter on this machine, before any job runs.
    if not cli_arguments.dry_run:
        ensure_sorter_installed(pipeline_config["sorting"]["sorter"])

    recording_paths = {}
    for session_argument in cli_arguments.sessions:
        session_name, recording_path = _parse_session_argument(parser, session_argument)

        if session_name in recording_paths:
            parser.error(f"Session names must be unique: {session_name}")

        recording_paths[session_name] = recording_path.as_posix()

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
        f"n_jobs={cli_arguments.cores}",
        "--directory",
        str(output_path),
        "--cores",
        str(cli_arguments.cores),
        # The default file backend names a metadata file after each output's
        # full path, which goes over the Windows path-length limit.
        "--persistence-backend",
        "db",
    ]
    if cli_arguments.dry_run:
        snakemake_command.append("--dry-run")
    if cli_arguments.until:
        until_steps = _expand_until_steps(cli_arguments.until, pipeline_config)
        snakemake_command.extend(["--until", *until_steps])

    return subprocess.run(snakemake_command, check=False).returncode


def _expand_until_steps(
    step_names: list[str], pipeline_config: PipelineConfig
) -> list[str]:
    """Include all enabled steps through the latest requested stopping step.

    Parameters
    ----------
    step_names
        Validated, nonempty list of steps requested through ``--until``.
    pipeline_config
        The loaded pipeline configuration.

    Returns
    -------
    until_steps
        Enabled steps in pipeline order, including the bad-channel union
        when stopping after detection with combined sessions.
    """
    last_step_index = max(PIPELINE_STEP_NAMES.index(name) for name in step_names)
    if (
        PIPELINE_STEP_NAMES[last_step_index] == "bad_channel_detection"
        and "combine_sessions" in pipeline_config
    ):
        last_step_index = PIPELINE_STEP_NAMES.index("bad_channel_union")

    until_steps = []
    for step_name in PIPELINE_STEP_NAMES[: last_step_index + 1]:
        if step_name == "bad_channel_union":
            if (
                "bad_channel_detection" in pipeline_config
                and "combine_sessions" in pipeline_config
            ):
                until_steps.append(step_name)
        elif step_name == "input_data" or step_name in pipeline_config:
            until_steps.append(step_name)

    return until_steps


def _validate_until_steps(
    parser: argparse.ArgumentParser,
    step_names: list[str],
    pipeline_config: PipelineConfig,
) -> None:
    """Check that the requested stopping steps are enabled in the config.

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
                    f"Cannot run until '{step_name}': this step is not enabled "
                    f"in your config. Add a '{section_name}' section or "
                    "choose an enabled step."
                )


def _parse_session_argument(
    parser: argparse.ArgumentParser, session_argument: str
) -> tuple[str, Path]:
    """Return the session name and recording path from one ``--sessions`` value.

    Two modes are supported. Either, the session name is passed explicitly
    e.g. my_sesion_name=C:/data/...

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
            f"Cannot find a session name for {session_argument}: its path has "
            f"{len(session_names)} components starting with 'ses-' "
            f"{session_names}, but needs exactly one. Pass the session "
            "explicitly as NAME=PATH."
        )

    return session_names[0], recording_path


if __name__ == "__main__":
    sys.exit(main())
