"""Handle the spikesorted show-error command."""

from spikesorted.cli import parse_slurm_logs as slurm_logs

NAME = "show-error"
HELP = f"""\
  spikesorted {NAME} SLURM_JOB_ID [--output-path OUTPUT_PATH]
      Print the error from a failed Slurm job's log."""


def run(show_error_arguments: list[str]) -> int:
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
    slurm_job_id, log_path = slurm_logs.find_job_log(
        show_error_arguments,
        command_name=NAME,
        description="Print the error from a failed job. Requires a Slurm job ID.",
    )

    job_error = slurm_logs.read_job_error(log_path)
    print(slurm_logs.format_job_error(slurm_job_id, job_error))

    return 0
