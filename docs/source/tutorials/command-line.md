# Run spikesorted through the command line

Spikesorted can be run using the command line interface through 
your system terminal. This is particularly useful when working on an HPC cluster.

Alternativey, spikesorted can be run directly in Python.

## Prepare a project

Each `spikesorted` run processes a single subject (with, optionally, multiple sessions)
through the pipeline.

`spikesorted` requires:

- the paths to your recoridng sessions (`--sessions`)
- The path to a pipeline configuration file ("--config-path")
- an output folder path (`--output-path`),
- The path to a pipeline config ("--config-path")
- for Slurm runs, the path to a Slurm configuration file (`--slurm`)

For example, to run the full pipeline locally:

```
spikesorted \
--sessions /ceph/my-lab/project/my-project/rawdata/sub-001/ses-001 \
/ceph/my-lab/project/my-project/rawdata/sub-001/ses-002 \
--output-path /ceph/project/my-project/derivatives/sub-001 \
--config-path /ceph/project/my-project/np-standard-kilosort4.yaml \
--slurm
```

This is quite verbose, and so a convenient
way to work is to run commands from your project root.

This allows using paths relavtive to the current directory,
and `spikesorted` will automatically find config and slurm files
in the current working directory, allowing you to skip these commands.

For example:

```text
my-project/
└── rawdata/
    └── sub-001/
        ├── ses-001/
        └── ses-002/
```

Change into that folder, e.g.

```bash
cd /ceph/project/my-project
```

To get started at SWC, copy the supplied configs into your project:

```bash
spikesorted setup-project-swc --slurm
```

Your project will then look like this:

```text
my-project/
├── np-standard-kilosort4.yaml
├── default-slurm-swc.yaml
└── rawdata/
    └── sub-001/
        ├── ses-001/
        └── ses-002/
```

You may edit these files for your recordings, sorter and cluster resources.
The `-swc` suffix to the `setup-project` command includes a Slurm profile
tailored for the SWC cluster.

To run locally, the command is then simply:

```bash
spikesorted \
--sessions rawdata/sub-001/ses-001/ephys/ rawdata/sub-001/ses-002/ephys/
--output-path derivatives/sub-001 \
--slurm
```

## Run with Slurm

From the project root, use relative paths and discover the configs automatically:

```bash
spikesorted \
--sessions rawdata/sub-001/ses-001/ephys/ rawdata/sub-001/ses-002/ephys/
--output-path derivatives/sub-001 \
```

and adding the `--slurm` tag if you want to run with Slurm.

A Slurm profile in the current folder does not enable Slurm by itself,
you must still pass `--slurm`.

### Session names

When a path contains a session name starting with `ses-`, that session
name is used in the output folder. Otherwise, specify a name
explicitly with `NAME=PATH`:

```bash
spikesorted \
--sessions my_session_name=/path/to/recording \
--output-path derivatives/sub-001 \
--slurm
```





### Inspect Slurm progress and logs

When running with Slurm, the pipeline will spawn multiple jobs,
which can be hard to keep track of. `spikesorted` provides a number of
convenience commands for checking on your job.

To keep track of the latest run, use:

```bash
spikesorted status derivatives/sub-001
```

The example output will look like:

```text
Slurm 4503215 (input_data): COMPLETED
Slurm 4503320 (bad_channel_detection): COMPLETED
Slurm 4503375 (raw_data_quality_metrics): COMPLETED
Slurm 4503374 (preprocessing): COMPLETED
Slurm 4503376 (sorting): RUNNING
Some of this run's Slurm jobs are still queued or running.
```

The Slurm job IDs can then be used to inspect the progress (or failure)
of individual jobs.

To inspect the logs of a running or finished Slurm job, use:

```bash
spikesorted show-log <job_id>
```

The Slurm job IDs can then be used to inspect the progress (or failure)
of individual jobs.

```bash
spikesorted show-last-run sorting --output-path derivatives/sub-001
```

If a job fails, extract its Python error with:

```bash
spikesorted show-error 4461771
```

If the run is finished and you cannot easily access the Slurm ID,
run from the output folder (or passing `--output-path`):

```bash
spikesorted show-last-run sorting
```

or any other step. To see the list of steps, use:

```bash
spikesorted print-step-names
```

### Submit the coordinator with sbatch

When running with `--slurm`, the pipeline will use the current node to
control job execution. This is nice as you can see the running logs,
but can be problematic if you disconnect from the HPC as the job will
die.

For a run that can continue independently of your interactive session, add
`--sbatch`. This submits the coordinator as a separate Slurm job and returns
after submission, so you can query progress from the same terminal:

```bash
spikesorted --sessions rawdata/sub-001/ses-001 rawdata/sub-001/ses-002 \
    --output-path derivatives/sub-001 --sbatch
```

You can then query the run using the commands above.

### Other optional arguments

| Option | Purpose |
| --- | --- |
| `--probe-path PATH` | Attach a probe from a ProbeInterface `.json` or `.prb` file to all input recordings. |
| `--stream-name NAME` | Select a recording stream explicitly when automatic detection is insufficient. |
| `--until STEP` | Stop after the named step; use `print-step-names` for accepted names. |
| `--dry-run` | Preview the jobs without executing them. |
| `--rerun-incomplete` | Rerun jobs whose outputs Snakemake marked incomplete. |
