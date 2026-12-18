"""Handle the spikesorted show-log command."""

from spikesorted.cli import parse_slurm_logs as slurm_logs

NAME = "show-log"
HELP = f"""\
  spikesorted {NAME} SLURM_JOB_ID [--output-path OUTPUT_PATH]
      Print a Slurm job's log so far."""


def run(show_log_arguments: list[str]) -> int:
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
    _, log_path = slurm_logs.find_job_log(
        show_log_arguments,
        command_name=NAME,
        description="Print a job's log as written so far. Requires a Slurm job ID.",
    )

    slurm_logs.print_job_log(log_path)

    return 0
