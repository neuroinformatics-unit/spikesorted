"""Locate Snakemake workflow logs and parse run and job events."""

import collections.abc
import dataclasses
import os
import pathlib
import re

COMPLETED_OUTCOME = "Completed successfully"
NOT_RECORDED_OUTCOME = "Not finished"
FAILURE_OUTCOME = "Failed"
CANCELLATION_OUTCOME = "Cancelled"


@dataclasses.dataclass
class JobStatus:
    """A job described by the coordinator log.

    Parameters
    ----------
    rule
        Name of the Snakemake rule the job runs.
    wildcards
        The job's wildcards as written in the log, e.g.
        ``session_name=ses-001, shank_id=0``.
    outputs
        The output paths declared for the job.
    slurm_ids
        Slurm job IDs the job was submitted under, one per submission.
    completed
        Whether the log records the job as finished.
    failed
        Whether the log records an error for the job, with no later finish.
    """

    rule: str
    wildcards: str = ""
    outputs: list[str] = dataclasses.field(default_factory=list)
    slurm_ids: list[str] = dataclasses.field(default_factory=list)
    completed: bool = False
    failed: bool = False


@dataclasses.dataclass
class RunStatus:
    """Recorded outcome and jobs from one coordinator log.

    Parameters
    ----------
    log_path
        The coordinator log the run was read from.
    date
        The run's start date as written in the log header.
    command
        The Snakemake command as written in the log header.
    outcome
        The workflow outcome recorded in the log.
    jobs
        Snakemake job ID to the job declared under it.
    last_completed
        Snakemake job ID of the most recently finished job, excluding
        the ``all`` rule. None when no job has finished.
    """

    log_path: pathlib.Path
    date: str = ""
    command: str = ""
    outcome: str = NOT_RECORDED_OUTCOME
    jobs: dict[str, JobStatus] = dataclasses.field(default_factory=dict)
    last_completed: str | None = None

    @property
    def is_slurm(self) -> bool:
        """Return whether the recorded command uses the Slurm executor."""
        return re.search(r"(?:--executor|-e)(?:=|\s+)slurm\b", self.command) is not None


def read_run_log(log_path: pathlib.Path) -> RunStatus:
    """Read job declarations, submissions and completion events from a log.

    Snakemake writes a job as an unindented ``rule <name>:`` line followed
    by indented fields. A failed job is written the same way under
    ``Error in rule <name>:``. The two blocks share field names, so the
    block a field belongs to is tracked, and an error block marks its job
    as failed without changing the declared job.

    Parameters
    ----------
    log_path
        The Snakemake workflow log.

    Returns
    -------
    run
        The run's header details, declared jobs and recorded outcome.
    """
    run = RunStatus(log_path)
    declared_job = None
    in_error_block = False

    log_text = log_path.read_text(encoding="utf-8", errors="replace")

    for log_line in log_text.splitlines():
        log_line = re.sub(r"\x1b\[[0-9;]*m", "", log_line)
        stripped_line = log_line.strip()

        if stripped_line.startswith("Date:"):
            run.date = stripped_line.removeprefix("Date:").strip()
        elif stripped_line.startswith("Command:"):
            run.command = stripped_line.removeprefix("Command:").strip()

        rule_declaration = re.match(
            r"(?:localrule|rule|checkpoint) (\w+):$", stripped_line
        )
        if rule_declaration is not None:
            declared_job = JobStatus(rule_declaration[1])
            in_error_block = False
        elif stripped_line.startswith("Error in rule "):
            declared_job = None
            in_error_block = True
        elif not log_line.startswith(" "):
            # Block fields are indented, so any other line ends the block.
            declared_job = None
            in_error_block = False
        elif declared_job is not None:
            _read_declaration_field(run, declared_job, stripped_line)
        elif in_error_block and stripped_line.startswith("jobid:"):
            failed_job_id = stripped_line.removeprefix("jobid:").strip()
            if failed_job_id in run.jobs:
                run.jobs[failed_job_id].failed = True

        _read_job_event(run, stripped_line)

    return run


def _read_declaration_field(
    run: RunStatus, declared_job: JobStatus, stripped_line: str
) -> None:
    """Store one indented field of a job declaration.

    Parameters
    ----------
    run
        The run being read. The job is registered on it at its ``jobid`` field.
    declared_job
        The job whose declaration block the field belongs to.
    stripped_line
        The field's log line, without surrounding whitespace.
    """
    if stripped_line.startswith("output:"):
        declared_outputs = stripped_line.removeprefix("output:").strip()
        declared_job.outputs = declared_outputs.split(", ")
    elif stripped_line.startswith("jobid:"):
        run.jobs[stripped_line.removeprefix("jobid:").strip()] = declared_job
    elif stripped_line.startswith("wildcards:"):
        declared_job.wildcards = stripped_line.removeprefix("wildcards:").strip()


def _read_job_event(run: RunStatus, stripped_line: str) -> None:
    """Update recorded job progress and workflow outcome from an event.

    Parameters
    ----------
    run
        The run being read, updated in place.
    stripped_line
        A log line, without surrounding whitespace.
    """
    submission = re.search(
        r"Job (\d+) has been submitted with SLURM jobid ([\w.+-]+)", stripped_line
    )
    if submission is not None and submission[1] in run.jobs:
        run.jobs[submission[1]].slurm_ids.append(submission[2])

    finish = re.search(r"Finished job(?:id)?: (\d+)", stripped_line)
    if finish is not None and finish[1] in run.jobs:
        finished_job = run.jobs[finish[1]]
        finished_job.completed = True
        # A job that failed and then succeeded on a retry is not a failure.
        finished_job.failed = False
        if finished_job.rule != "all":
            run.last_completed = finish[1]

    if re.search(r"\(100%\) done$", stripped_line) or stripped_line.startswith(
        "Nothing to be done"
    ):
        run.outcome = COMPLETED_OUTCOME
    if stripped_line.startswith(("Error in rule ", "WorkflowError:", "LockException:")):
        run.outcome = FAILURE_OUTCOME
    if "Exiting because a job execution failed" in stripped_line:
        run.outcome = FAILURE_OUTCOME
    if (
        "Terminating processes on user request" in stripped_line
        or "Cancelling snakemake on user request" in stripped_line
    ):
        run.outcome = CANCELLATION_OUTCOME


def run_log_paths(output_path: pathlib.Path) -> set[pathlib.Path]:
    """List the Snakemake logs for one subject output folder."""
    return set((output_path / ".snakemake" / "log").glob("*.snakemake.log"))


def has_lock_error(new_logs: set[pathlib.Path]) -> bool:
    """Check for a lock error only when one log identifies the failed run."""
    if len(new_logs) != 1:
        return False

    (log_path,) = new_logs
    with log_path.open(encoding="utf-8", errors="replace") as log_file:
        return any(line.strip() == "LockException:" for line in log_file)


def latest_run_log(output_path: pathlib.Path) -> pathlib.Path | None:
    """Find the latest pipeline log in one subject folder.

    Parameters
    ----------
    output_path
        Subject output folder.

    Returns
    -------
    log_path
        The newest Snakemake workflow log, or None if no run was found.
    """
    return max(run_log_paths(output_path), default=None)


def find_output_folders(
    search_path: pathlib.Path, log_folder: str
) -> collections.abc.Iterator[pathlib.Path]:
    """Yield folders containing the requested log directory.

    Parameters
    ----------
    search_path
        Subject output folder or a project folder containing subjects.
    log_folder
        Directory to look for, either ``logs`` or ``.snakemake``.
    """
    for folder, subfolders, _ in os.walk(search_path):
        if log_folder in subfolders:
            yield pathlib.Path(folder)

        # Skip log contents and potentially large per-shank outputs.
        for name in list(subfolders):
            if name == "logs" or name.startswith((".", "shank-")):
                subfolders.remove(name)


def find_last_run_log(search_path: pathlib.Path) -> pathlib.Path | None:
    """Find the newest timestamped run at or below the search folder.

    Parameters
    ----------
    search_path
        Subject output folder or a project folder containing subjects.

    Returns
    -------
    log_path
        The most recent pipeline log, or None if none was found.
    """
    logs: list[pathlib.Path] = []
    for folder in find_output_folders(search_path, ".snakemake"):
        log_path = latest_run_log(folder)
        if log_path is not None:
            logs.append(log_path)

    return max(logs, key=lambda path: path.name) if logs else None
