"""Find, display and parse Slurm job logs."""

import argparse
import dataclasses
import pathlib
import re
import shutil
import sys

from spikesorted.cli import parse_snakemake_logs as logs

NUM_FALLBACK_LINES = 20


@dataclasses.dataclass
class JobError:
    """The error found in one Slurm job's log.

    Parameters
    ----------
    log_path
        The Slurm job's log.
    rule
        Name of the Snakemake rule the job ran, empty when not recorded.
    wildcards
        The job's wildcards as written in the log, e.g.
        ``session_name=ses-001, shank_id=0``.
    error_summary
        The Python exception and its message. Empty when no error was found.
    traceback_lines
        The ``File ...`` lines logged below the exception.
    last_log_lines
        The end of the log, filled only when no error was found.
    """

    log_path: pathlib.Path
    rule: str = ""
    wildcards: str = ""
    error_summary: str = ""
    traceback_lines: list[str] = dataclasses.field(default_factory=list)
    last_log_lines: list[str] = dataclasses.field(default_factory=list)


def find_job_log(
    command_arguments: list[str], command_name: str, description: str
) -> tuple[str, pathlib.Path]:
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
        type=pathlib.Path,
        default=pathlib.Path.cwd(),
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


def print_job_log(log_path: pathlib.Path) -> None:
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


def find_slurm_log(search_path: pathlib.Path, slurm_job_id: str) -> pathlib.Path | None:
    """Find a Slurm job's log in the output folders at or below a folder.

    Parameters
    ----------
    search_path
        The folder to search. It can be an output folder or any folder
        above one.
    slurm_job_id
        The Slurm job ID, as in ``submitted with SLURM jobid 4461771``.

    Returns
    -------
    log_path
        The job's log, or None when there is no log for the ID.
    """
    for output_path in logs.find_output_folders(search_path, "logs"):
        paths = find_slurm_logs(output_path, [slurm_job_id])
        if paths:
            return paths[0]

    return None


def find_slurm_logs(
    output_path: pathlib.Path, job_ids: list[str]
) -> list[pathlib.Path]:
    """Find worker and coordinator logs in one subject's timestamped runs.

    Parameters
    ----------
    output_path
        Subject output folder.
    job_ids
        Slurm job IDs in submission order.

    Returns
    -------
    paths
        Available logs in submission order, preferring the newest run per ID.
    """
    missing = set(job_ids)
    found: dict[str, pathlib.Path] = {}
    for folder in sorted((output_path / "logs").glob("*/slurm"), reverse=True):
        if not missing:
            break

        for path in folder.rglob("*.log"):
            if path.stem in missing and path.is_file():
                found[path.stem] = path
                missing.remove(path.stem)
                if not missing:
                    break

    return [found[job_id] for job_id in job_ids if job_id in found]


def read_job_error(log_path: pathlib.Path) -> JobError:
    """Read the rule, wildcards and Python error from a Slurm job's log.

    The steps are Python, so the error is the first line starting with an
    exception name ending in ``Error``. Snakemake logs it as
    ``ValueError in file "<path>", line 65:``, then the message and the
    ``File ...`` lines it was raised from. When there is no such line, for
    example when Slurm stopped the job, the end of the log is kept.

    Parameters
    ----------
    log_path
        The Slurm job's log.

    Returns
    -------
    job_error
        The error found in the log.
    """
    job_error = JobError(log_path)

    log_lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()

    error_lines: list[str] = []
    in_error = False

    for log_line in log_lines:
        stripped_line = log_line.strip()

        rule_declaration = re.match(
            r"(?:localrule|rule|checkpoint) (\w+):$", stripped_line
        )
        if rule_declaration is not None:
            job_error.rule = rule_declaration[1]
        elif stripped_line.startswith("wildcards:"):
            job_error.wildcards = stripped_line.removeprefix("wildcards:").strip()

        if in_error and log_line.startswith(("[", "Error in rule ")):
            # A timestamp or Snakemake's own summary ends the error.
            break

        if len(error_lines) == 0 and re.match(r"\w+Error\b", log_line) is not None:
            in_error = True

        if in_error and stripped_line.startswith("File "):
            job_error.traceback_lines.append(stripped_line)
        elif in_error:
            error_lines.append(stripped_line)

    if len(error_lines) > 0:
        job_error.error_summary = _summarise_error(error_lines)
    else:
        job_error.last_log_lines = log_lines[-NUM_FALLBACK_LINES:]

    return job_error


def _summarise_error(error_lines: list[str]) -> str:
    """Join a Python error's log lines as ``ExceptionName: message``.

    Parameters
    ----------
    error_lines
        The error's lines, without the ``File ...`` lines. Snakemake writes
        the first as ``ValueError in file "<path>", line 65:``.

    Returns
    -------
    error_summary
        The exception name and message. The lines are joined unchanged when
        the first is not in the expected form.
    """
    snakemake_header = re.match(r"(\w+) in file .+, line \d+:$", error_lines[0])
    if snakemake_header is None:
        return "\n".join(error_lines)

    error_message = "\n".join(error_lines[1:])

    return f"{snakemake_header[1]}: {error_message}"


def format_job_error(slurm_job_id: str, job_error: JobError) -> str:
    """Format a Slurm job's error for ``spikesorted show-error``.

    Parameters
    ----------
    slurm_job_id
        The Slurm job ID.
    job_error
        The error from ``read_job_error``.

    Returns
    -------
    error_text
        The text ``spikesorted show-error`` prints.
    """
    rule_label = job_error.rule or "rule not recorded"
    wildcards_label = job_error.wildcards or "no wildcards"

    lines = [
        f"Slurm job {slurm_job_id}: {rule_label} ({wildcards_label})",
        f"Log: {job_error.log_path}",
        "",
    ]

    if job_error.error_summary == "":
        num_last_lines = len(job_error.last_log_lines)
        lines.append(f"No Python error found. Last {num_last_lines} lines of the log:")
        for log_line in job_error.last_log_lines:
            lines.append(f"  {log_line}")
    else:
        lines.append(job_error.error_summary)

        if len(job_error.traceback_lines) > 0:
            lines.extend(["", "Raised from:"])
            for traceback_line in job_error.traceback_lines:
                lines.append(f"  {traceback_line}")

    return "\n".join(lines)
