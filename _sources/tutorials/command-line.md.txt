# Command line

Run `spikesorted` from your terminal, either locally or on a Slurm cluster.
You can also use the [Python API](python-api.md).

## Prepare a project

Each run processes one subject. You can include one or more recording
sessions in the same run.

- **Recording sessions** (`--sessions`): one path per session, in the order you want to process them.
- **Output folder** (`--output-path`): where to save results for this subject.
- **Pipeline config** (`--config-path`): a YAML file that specifies the steps and sorter.
- **Slurm profile** (`--slurm`): a YAML file that sets cluster resources for Slurm runs only.

With absolute paths, you can run the pipeline locally from any directory.

```bash
spikesorted \
    --sessions /ceph/project/my-project/rawdata/sub-001/ses-001/ephys \
               /ceph/project/my-project/rawdata/sub-001/ses-002/ephys \
    --output-path /ceph/project/my-project/derivatives/sub-001 \
    --config-path /ceph/project/my-project/np-standard-kilosort4.yaml
```

This command is quite verbose. A convenient way to keep commands shorter
is to run them from your project root.

You can then use paths relative to the current directory, and `spikesorted`
will automatically find the pipeline config and Slurm profile there.

For example, in a project like this:

```text
my-project/
└── rawdata/
    └── sub-001/
        ├── ses-001/ephys/
        └── ses-002/ephys/
```

Change into the project root, `my-project/`.

```bash
cd /ceph/project/my-project
```

Run `spikesorted setup-project` to copy the default pipeline config.
Add `--slurm` to also copy the default Slurm profile.

At SWC, use the following command to copy both the pipeline config and
the SWC Slurm profile.

```bash
spikesorted setup-project-swc --slurm
```

You can now edit the two YAML files to suit your recordings and cluster resources.

```text
my-project/
├── np-standard-kilosort4.yaml
├── default-slurm-swc.yaml
└── rawdata/
    └── sub-001/
        ├── ses-001/ephys/
        └── ses-002/ephys/
```

```{admonition} Automatic config discovery
:class: note

`spikesorted` will automatically find your pipeline config and, with `--slurm`,
your Slurm profile if there’s only one of each in the current directory.
```

From the project root, use relative paths to run both sessions on Slurm.

```bash
spikesorted \
    --sessions rawdata/sub-001/ses-001/ephys \
               rawdata/sub-001/ses-002/ephys \
    --output-path derivatives/sub-001 \
    --slurm
```

Omit `--slurm` to run locally.

**Session names**

If a path contains exactly one [NeuroBlueprint](https://neuroblueprint.neuroinformatics.dev/latest/specification.html)-formatted session name (`ses-<id>`),
`spikesorted` uses it to name the output folder for that session.
Otherwise, specify a name
explicitly with `NAME=PATH`:

```bash
spikesorted \
    --sessions my_session_name=/path/to/recording \
    --output-path derivatives/sub-001 \
    --slurm
```

## Running with Slurm

### Inspect Slurm progress and logs

When running with Slurm, the pipeline will spawn multiple jobs,
which can be hard to keep track of. `spikesorted` provides a number of
convenience commands for checking on your job.

To see the progress of the latest run, use:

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
