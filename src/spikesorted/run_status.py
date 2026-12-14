"""Inspect existing Snakemake logs and Slurm jobs without changing a run."""

import os
import re
import sqlite3
import subprocess
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

RETRY_MESSAGE = "Folder unlocked. Retrying the pipeline..."
COMPLETED_OUTCOME = "Completed successfully"
NOT_RECORDED_OUTCOME = "Not finished"
FAILURE_OUTCOME = "Failed"
CANCELLATION_OUTCOME = "Cancelled"

LOCKED_STATE = "Locked, by a run that is active or by one that was killed"


@dataclass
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
    outputs: list[str] = field(default_factory=list)
    slurm_ids: list[str] = field(default_factory=list)
    completed: bool = False
    failed: bool = False


@dataclass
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

    log_path: Path
    date: str = ""
    command: str = ""
    outcome: str = NOT_RECORDED_OUTCOME
    jobs: dict[str, JobStatus] = field(default_factory=dict)
    last_completed: str | None = None

    @property
    def is_slurm(self) -> bool:
        """Return whether the recorded command uses the Slurm executor."""
        return re.search(r"(?:--executor|-e)(?:=|\s+)slurm\b", self.command) is not None


@dataclass
class RunStatusReport:
    """Everything ``spikesorted status`` shows for one subject output folder.

    Parameters
    ----------
    latest_run
        The most recent run. None when no run log exists, in which case
        the other fields keep their defaults.
    lock_state
        Description of the Snakemake lock records.
    is_slurm_run
        Whether the latest run was started with the Slurm executor.
    slurm_states
        Slurm job ID to the state reported by the scheduler.
    slurm_messages
        Notes on the scheduler queries, including queries that failed.
    unfinished_job_outputs
        Snakemake job ID to ``(output path, state on disk)`` pairs, for each
        job the log does not record as finished.
    """

    latest_run: RunStatus | None
    lock_state: str = ""
    is_slurm_run: bool = False
    slurm_states: dict[str, str] = field(default_factory=dict)
    slurm_messages: list[str] = field(default_factory=list)
    unfinished_job_outputs: dict[str, list[tuple[str, str]]] = field(
        default_factory=dict
    )


def read_run_log(log_path: Path) -> RunStatus:
    """Read job declarations, submissions and completion events from a log.

    Snakemake writes a job as an unindented ``rule <name>:`` line followed
    by indented fields. A failed job is written the same way under
    ``Error in rule <name>:``. The two blocks share field names, so the
    block a field belongs to is tracked, and an error block marks its job
    as failed without changing the declared job.

    Parameters
    ----------
    log_path
        A pipeline log or a legacy Snakemake coordinator log.

    Returns
    -------
    run
        The run's header details, declared jobs and recorded outcome.
    """
    run = RunStatus(log_path)
    declared_job = None
    in_error_block = False

    log_text = log_path.read_text(encoding="utf-8", errors="replace")

    # A lock recovery appends a new Snakemake invocation to the same log.
    for log_line in log_text.rpartition(RETRY_MESSAGE)[2].splitlines():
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


def query_slurm(slurm_job_ids: list[str]) -> tuple[dict[str, str], list[str]]:
    """Query accounting and queue state for the run's submitted job IDs.

    The queue is queried after accounting, so that the queue's state is
    kept for a job reported by both.

    Parameters
    ----------
    slurm_job_ids
        Slurm job IDs recorded in the coordinator log.

    Returns
    -------
    slurm_states
        Slurm job ID to its reported state. A job neither command reports
        is absent.
    slurm_messages
        Notes on the queries, including queries that failed.
    """
    slurm_states: dict[str, str] = {}
    slurm_messages: list[str] = []

    if len(slurm_job_ids) == 0:
        return slurm_states, ["The log records no submitted Slurm jobs."]

    joined_job_ids = ",".join(slurm_job_ids)

    sacct_result = _run_slurm_command(
        ["sacct", "-j", joined_job_ids, "-n", "-P", "--format=JobIDRaw,State"],
        slurm_messages,
    )
    if sacct_result is not False:
        if sacct_result.returncode != 0:
            slurm_messages.append(
                f"Could not get job states from sacct: {sacct_result.stderr.strip()}"
            )
        else:
            _store_slurm_states(slurm_states, sacct_result.stdout, slurm_job_ids)

    squeue_result = _run_slurm_command(
        ["squeue", "-j", joined_job_ids, "-h", "-o", "%i|%T"], slurm_messages
    )
    if squeue_result is not False:
        # squeue exits with this error, not an empty listing, when the
        # requested job has already left the queue.
        jobs_left_queue = "Invalid job id" in squeue_result.stderr

        if squeue_result.returncode != 0 and not jobs_left_queue:
            slurm_messages.append(
                f"Could not get job states from squeue: {squeue_result.stderr.strip()}"
            )
        else:
            _store_slurm_states(slurm_states, squeue_result.stdout, slurm_job_ids)

            if squeue_result.stdout.strip() == "":
                slurm_messages.append(
                    "None of this run's Slurm jobs are still queued or running."
                )
            else:
                slurm_messages.append(
                    "Some of this run's Slurm jobs are still queued or running."
                )

    return slurm_states, slurm_messages


def _run_slurm_command(
    command: list[str], slurm_messages: list[str]
) -> subprocess.CompletedProcess | Literal[False]:
    """Run a Slurm query, noting in the messages when it cannot be run.

    A missing Slurm installation or an unresponsive scheduler is expected,
    for example when the status is inspected away from the cluster.

    Parameters
    ----------
    command
        The Slurm command and its arguments.
    slurm_messages
        Notes on the queries, appended to when the command cannot be run.

    Returns
    -------
    command_result
        The finished command, whatever its exit code. False when the
        command could not be run or timed out.
    """
    try:
        command_result = subprocess.run(
            command, capture_output=True, text=True, timeout=15
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        slurm_messages.append(f"Could not run {command[0]}: {error}")
        return False

    return command_result


def _store_slurm_states(
    slurm_states: dict[str, str], command_output: str, slurm_job_ids: list[str]
) -> None:
    """Store the state from each ``job ID|state`` line of a Slurm query.

    Lines for other IDs are skipped. These include the ``.batch`` and
    ``.extern`` steps that accounting lists under each job.

    Parameters
    ----------
    slurm_states
        Slurm job ID to its reported state, updated in place.
    command_output
        Standard output of ``sacct`` or ``squeue``.
    slurm_job_ids
        Slurm job IDs recorded in the coordinator log.
    """
    for output_line in command_output.splitlines():
        line_fields = output_line.strip().split("|")
        if len(line_fields) >= 2 and line_fields[0] in slurm_job_ids:
            slurm_states[line_fields[0]] = line_fields[1]


def read_lock_state(output_path: Path) -> str:
    """Read file or default SQLite lock records without acquiring a lock.

    Parameters
    ----------
    output_path
        The subject folder.

    Returns
    -------
    lock_state
        Description of the lock records found.
    """
    persistence_path = output_path / ".snakemake"

    if any((persistence_path / "locks").glob("*.lock")):
        return LOCKED_STATE

    database_path = persistence_path / "metadata.db"
    if database_path.is_file():
        try:
            with closing(
                sqlite3.connect(f"{database_path.as_uri()}?mode=ro", uri=True)
            ) as database:
                lock_record = database.execute(
                    "SELECT 1 FROM snakemake_locks LIMIT 1"
                ).fetchone()
        except sqlite3.Error as error:
            return f"Could not be read: {error}"

        if lock_record is not None:
            return LOCKED_STATE

    return "Not locked"


def _output_state(declared_output_path: Path) -> str:
    """Describe what exists on disk at a job's declared output.

    Parameters
    ----------
    declared_output_path
        Absolute path of an output declared for a job.

    Returns
    -------
    output_state
        Whether the output is missing, a file, or an empty or filled folder.
        An unfinished job can leave any of these behind.
    """
    if declared_output_path.is_file():
        return "file exists"

    if not declared_output_path.is_dir():
        return "missing"

    if not any(declared_output_path.iterdir()):
        return "folder exists but is empty"

    return "folder exists and has files"


def latest_run_log(output_path: Path) -> Path | None:
    """Find the latest pipeline log in one subject folder.

    Parameters
    ----------
    output_path
        Subject output folder.

    Returns
    -------
    log_path
        Latest timestamped log, falling back to legacy Snakemake logs.
    """
    log_path = max((output_path / "logs").glob("*/pipeline.log"), default=None)
    if log_path is not None:
        return log_path
    legacy_folder = output_path / ".snakemake" / "log"
    return max(legacy_folder.glob("*.snakemake.log"), default=None)


def find_last_run_log(search_path: Path) -> Path | None:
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
    logs: list[Path] = []
    for folder, subfolders, _ in os.walk(search_path):
        if "logs" in subfolders or ".snakemake" in subfolders:
            log_path = latest_run_log(Path(folder))
            if log_path is not None:
                logs.append(log_path)
        for name in list(subfolders):
            if name == "logs" or name.startswith((".", "shank-")):
                subfolders.remove(name)

    return max(logs, key=_run_timestamp) if logs else None


def legacy_step_logs(run: RunStatus, step: str) -> list[Path]:
    """Find only Slurm jobs submitted by this run in a shared legacy log folder.

    Parameters
    ----------
    run
        Parsed Snakemake run.
    step
        Rule whose logs to retrieve.

    Returns
    -------
    paths
        Available job logs for the requested step.
    """
    folder = run.log_path.parents[1] / "slurm_logs" / f"rule_{step}"
    paths: list[Path] = []
    for job in run.jobs.values():
        if job.rule == step:
            for job_id in job.slurm_ids:
                paths.extend(folder.rglob(f"{job_id}.log"))
    return paths


def _run_timestamp(log_path: Path) -> str:
    """Compare run timestamps across current and legacy naming formats.

    Parameters
    ----------
    log_path
        The run log.

    Returns
    -------
    timestamp
        Date and time digits in year-first order.
    """
    name = log_path.parent.name if log_path.name == "pipeline.log" else log_path.name
    return re.sub(r"\D", "", name.split("+")[0])


def inspect_run_status(output_path: Path) -> RunStatusReport:
    """Inspect the latest run's log, job outputs and scheduler state.

    Parameters
    ----------
    output_path
        The subject folder, absolute.

    Returns
    -------
    report
        The latest run, with its lock, scheduler and output state.
    """
    log_path = latest_run_log(output_path)
    if log_path is None:
        return RunStatusReport(latest_run=None)

    latest_run = read_run_log(log_path)
    report = RunStatusReport(latest_run)

    report.lock_state = read_lock_state(output_path)

    report.is_slurm_run = latest_run.is_slurm

    if report.is_slurm_run and latest_run.outcome != COMPLETED_OUTCOME:
        slurm_job_ids = []
        for job in latest_run.jobs.values():
            for slurm_id in job.slurm_ids:
                if slurm_id not in slurm_job_ids:
                    slurm_job_ids.append(slurm_id)

        report.slurm_states, report.slurm_messages = query_slurm(slurm_job_ids)

    for job_id, job in latest_run.jobs.items():
        if job.completed or job.rule == "all":
            continue

        output_states = []
        for declared_output in job.outputs:
            declared_output_path = Path(declared_output)
            if not declared_output_path.is_absolute():
                declared_output_path = output_path / declared_output_path

            output_states.append(
                (str(declared_output_path), _output_state(declared_output_path))
            )

        report.unfinished_job_outputs[job_id] = output_states

    return report


def format_run_status(report: RunStatusReport) -> str:
    """Format a run's status report as text.

    Parameters
    ----------
    report
        The report from ``inspect_run_status``.

    Returns
    -------
    status_text
        The text ``spikesorted status`` prints.
    """
    latest_run = report.latest_run
    if latest_run is None:
        return "No pipeline run found in this output folder."

    if latest_run.log_path.name == "pipeline.log":
        lines = [f"Latest run logs: {latest_run.log_path.parent}"]
    else:
        lines = [f"Latest run: {latest_run.log_path}"]
    if latest_run.date != "":
        lines.append(f"Started: {latest_run.date}")
    lines.append(f"Outcome: {latest_run.outcome}")

    if latest_run.outcome == COMPLETED_OUTCOME:
        return "\n".join(lines)

    if latest_run.outcome == NOT_RECORDED_OUTCOME:
        lines.append("The run is still going, or it was killed before it could finish.")

    if report.is_slurm_run:
        lines.append("Run on: Slurm")
    else:
        lines.append("Run on: this machine")

    lines.append(f"Output folder lock: {report.lock_state}")

    lines.extend(_format_job_lines(report, latest_run))

    lines.extend(report.slurm_messages)

    if report.is_slurm_run and latest_run.outcome == FAILURE_OUTCOME:
        lines.append(
            "Print a failed job's error with: spikesorted show-error SLURM_JOB_ID"
        )

    return "\n".join(lines)


def _format_job_lines(report: RunStatusReport, latest_run: RunStatus) -> list[str]:
    """Format the latest run's completed, unfinished and submitted jobs.

    Parameters
    ----------
    report
        The report from ``inspect_run_status``.
    latest_run
        The report's latest run.

    Returns
    -------
    lines
        One line per job or Slurm submission, with output paths indented
        below their job.
    """
    lines = []

    if latest_run.last_completed is not None:
        last_completed_job = latest_run.jobs[latest_run.last_completed]
        lines.append(f"Last finished job: {_job_label(last_completed_job)}")
        for declared_output in last_completed_job.outputs:
            lines.append(f"  {declared_output}")
    else:
        lines.append("No job has finished.")

    for job_id, output_states in report.unfinished_job_outputs.items():
        unfinished_job = latest_run.jobs[job_id]

        if unfinished_job.failed:
            lines.append(f"Failed job: {_job_label(unfinished_job)}")
        else:
            lines.append(f"Unfinished job: {_job_label(unfinished_job)}")

        for declared_output_path, output_state in output_states:
            lines.append(f"  {declared_output_path}: {output_state}")

    for job in latest_run.jobs.values():
        for slurm_id in job.slurm_ids:
            slurm_state = report.slurm_states.get(slurm_id, "Unknown")
            lines.append(f"Slurm {slurm_id} ({job.rule}): {slurm_state}")

    return lines


def _job_label(job: JobStatus) -> str:
    """Return a job's rule and wildcards for display.

    Parameters
    ----------
    job
        A job described by the coordinator log.

    Returns
    -------
    job_label
        The rule name, followed by the wildcards in brackets.
    """
    wildcards_label = job.wildcards or "no wildcards"
    return f"{job.rule} ({wildcards_label})"
