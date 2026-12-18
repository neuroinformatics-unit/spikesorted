"""Handle the spikesorted status command."""

import argparse
import contextlib
import dataclasses
import pathlib
import sqlite3
import subprocess
import typing

from spikesorted.cli import parse_snakemake_logs as logs

LOCKED_STATE = "Locked, by a run that is active or by one that was killed"

NAME = "status"
HELP = f"""\
  spikesorted {NAME} OUTPUT_PATH
      Show the status of the latest pipeline run."""


@dataclasses.dataclass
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

    latest_run: logs.RunStatus | None
    lock_state: str = ""
    is_slurm_run: bool = False
    slurm_states: dict[str, str] = dataclasses.field(default_factory=dict)
    slurm_messages: list[str] = dataclasses.field(default_factory=list)
    unfinished_job_outputs: dict[str, list[tuple[str, str]]] = dataclasses.field(
        default_factory=dict
    )


def run(status_arguments: list[str]) -> int:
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
    status_parser = argparse.ArgumentParser(
        prog=f"spikesorted {NAME}",
        description="Inspect the latest local or Slurm run in a subject output folder.",
    )
    paths = status_parser.add_mutually_exclusive_group(required=True)
    paths.add_argument(
        "folder",
        nargs="?",
        metavar="OUTPUT_PATH",
        type=pathlib.Path,
        help="Subject output folder.",
    )
    paths.add_argument(
        "--output-path", type=pathlib.Path, help="Subject output folder."
    )
    options = status_parser.parse_args(status_arguments)

    output_path = (options.folder or options.output_path).absolute()
    if not output_path.is_dir():
        status_parser.error(f"The output folder does not exist: {output_path}")

    report = inspect_run_status(output_path)
    print(format_run_status(report))

    return 0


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
) -> subprocess.CompletedProcess | typing.Literal[False]:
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


def read_lock_state(output_path: pathlib.Path) -> str:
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
            with contextlib.closing(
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


def _output_state(declared_output_path: pathlib.Path) -> str:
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


def inspect_run_status(output_path: pathlib.Path) -> RunStatusReport:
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
    log_path = logs.latest_run_log(output_path)
    if log_path is None:
        return RunStatusReport(latest_run=None)

    latest_run = logs.read_run_log(log_path)
    report = RunStatusReport(latest_run)

    report.lock_state = read_lock_state(output_path)

    report.is_slurm_run = latest_run.is_slurm

    if report.is_slurm_run and latest_run.outcome != logs.COMPLETED_OUTCOME:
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
            declared_output_path = pathlib.Path(declared_output)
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

    lines = [f"Latest run: {latest_run.log_path}"]
    if latest_run.date != "":
        lines.append(f"Started: {latest_run.date}")
    lines.append(f"Outcome: {latest_run.outcome}")

    if latest_run.outcome == logs.COMPLETED_OUTCOME:
        return "\n".join(lines)

    if latest_run.outcome == logs.NOT_RECORDED_OUTCOME:
        if latest_run.last_completed is not None:
            last_step = latest_run.jobs[latest_run.last_completed].rule
            lines.append(f"Last recorded completed step: {last_step}.")
        lines.append(
            "The run is either still going, was killed, or was requested to stop "
            "at an intermediate step with --until."
        )

    if report.is_slurm_run:
        lines.append("Run on: Slurm")
    else:
        lines.append("Run on: this machine")

    lines.append(f"Output folder lock: {report.lock_state}")

    lines.extend(_format_job_lines(report, latest_run))

    lines.extend(report.slurm_messages)

    if report.is_slurm_run and latest_run.outcome == logs.FAILURE_OUTCOME:
        lines.append(
            "Print a failed job's error with: spikesorted show-error SLURM_JOB_ID"
        )

    return "\n".join(lines)


def _format_job_lines(report: RunStatusReport, latest_run: logs.RunStatus) -> list[str]:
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


def _job_label(job: logs.JobStatus) -> str:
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
