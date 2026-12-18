"""Submit the SpikeSorted coordinator to Slurm with sbatch."""

import pathlib
import shlex
import subprocess
import sys


def submit_coordinator(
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
