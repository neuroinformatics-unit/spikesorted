"""Handle the spikesorted show-last-run command."""

import argparse
import pathlib

from spikesorted.cli import parse_slurm_logs as slurm_logs
from spikesorted.cli import parse_snakemake_logs as logs
from spikesorted.validation import rule_name_validation as rules

NAME = "show-last-run"
HELP = f"""\
  spikesorted {NAME} STEP [--output-path OUTPUT_PATH]
      Print the step's Slurm job logs from the latest run.
      Local runs display the full workflow log."""


def run(arguments: list[str]) -> int:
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
    parser = argparse.ArgumentParser(
        prog=f"spikesorted {NAME}",
        description=(
            "Inspect a step in the latest run. Slurm runs show the step's job "
            "logs across sessions and shanks. Local runs show the full workflow log."
        ),
    )
    parser.add_argument(
        "step",
        choices=rules.PIPELINE_STEP_NAMES,
        metavar="STEP",
        help="Pipeline step name. List them with spikesorted print-step-names.",
    )
    parser.add_argument(
        "--output-path",
        type=pathlib.Path,
        default=pathlib.Path.cwd(),
        help="Search this folder and its subfolders (default: current folder).",
    )
    options = parser.parse_args(arguments)
    search_path = options.output_path.absolute()
    log_path = logs.find_last_run_log(search_path)
    if log_path is None:
        parser.error(f"No pipeline run found under {search_path}. Pass --output-path.")

    run = logs.read_run_log(log_path)
    jobs = [job for job in run.jobs.values() if job.rule == options.step]
    if not jobs:
        parser.error(f"No {options.step} job recorded in the latest run ({log_path}).")
    if not run.is_slurm:
        print("Local jobs share one pipeline log. Showing the full run.")
        slurm_logs.print_job_log(log_path)
        return 0

    job_ids: list[str] = []
    for job in jobs:
        job_ids.extend(job.slurm_ids)

    output_path = log_path.parents[2]
    submitted_logs = slurm_logs.find_slurm_logs(output_path, job_ids)
    if not submitted_logs:
        parser.error(f"No {options.step} log available yet. Check {log_path}.")
    for job_log in submitted_logs:
        slurm_logs.print_job_log(job_log)
    return 0
