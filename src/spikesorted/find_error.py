"""Find and report the error in a failed Slurm job's Snakemake log."""

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

NUM_FALLBACK_LINES = 20


@dataclass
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

    log_path: Path
    rule: str = ""
    wildcards: str = ""
    error_summary: str = ""
    traceback_lines: list[str] = field(default_factory=list)
    last_log_lines: list[str] = field(default_factory=list)


def find_slurm_log(search_path: Path, slurm_job_id: str) -> Path | None:
    """Find a Slurm job's log in the output folders at or below a folder.

    Search timestamped run folders and the older ``.snakemake/slurm_logs``
    location for worker and coordinator logs.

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
    for folder_path, subfolder_names, _ in os.walk(search_path):
        # Step outputs are below ``shank-<id>`` folders. They can hold many
        # files and no Slurm logs, so they are not searched.
        for subfolder_name in list(subfolder_names):
            if subfolder_name.startswith("shank-"):
                subfolder_names.remove(subfolder_name)

        if "logs" in subfolder_names:
            log_paths = sorted(
                (Path(folder_path) / "logs").glob(f"*/slurm/**/{slurm_job_id}.log")
            )
            if log_paths:
                return log_paths[-1]

        if ".snakemake" in subfolder_names:
            subfolder_names.remove(".snakemake")
            legacy_folder = Path(folder_path) / ".snakemake" / "slurm_logs"
            log_paths = sorted(legacy_folder.rglob(f"{slurm_job_id}.log"))
            if log_paths:
                return log_paths[0]

    return None


def read_job_error(log_path: Path) -> JobError:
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
