# Run spikesorted through the command line

## Inspect a local or Slurm run

Use `status` to check the latest pipeline run for a subject. You can also
pass the folder as `--output-path derivatives/sub-001`.

```bash
spikesorted status derivatives/sub-001
```

The report shows the recorded outcome. If the run did not finish successfully,
it also shows the last completed job and checks the outputs of unfinished jobs.
For Slurm runs, it queries the recorded job IDs through `sacct` and `squeue`.

Lock records may be stale, and existing files may be partial or from earlier
runs. Local processes are not inspected, so an unfinished local log cannot
distinguish a running pipeline from an interrupted one. Status inspection does
not unlock or modify the run.

### Read the logs for a step

```bash
spikesorted show-last-run postprocessing --output-path derivatives/sub-001
```

On Slurm, this prints the available postprocessing logs across sessions and
shanks. Local jobs share a single Snakemake log, so the command prints the
full workflow log. If the latest run skipped postprocessing, the command
reports that no job was recorded for it.

Without `--output-path`, `show-last-run` searches the current folder and its
subfolders and selects the most recent run across subjects.

## Inspect a Slurm job

`show-log` and `show-error` require a Slurm job ID. Use the number in
Snakemake's `submitted with SLURM jobid` message. For example, to read the
output so far or inspect a failure for job 4473178, run

```bash
spikesorted show-log 4473178 --output-path derivatives/sub-001
spikesorted show-error 4473178 --output-path derivatives/sub-001
```

Both commands search the current folder and its subfolders if you omit
`--output-path`. A queued job has no log until it starts.

You can also browse the job logs under `logs/<timestamp>/slurm/` in the
subject output folder. Snakemake keeps the workflow log for both local and
Slurm runs in `.snakemake/log/`.
