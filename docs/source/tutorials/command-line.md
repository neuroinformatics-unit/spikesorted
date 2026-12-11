# Run spikesorted through the command line

## Inspect a run

```bash
spikesorted status derivatives/sub-001
```

This lists the latest three Snakemake runs and inspects the newest log. It reports
successful completion when recorded, or the last completed job and the outputs
of jobs without a recorded completion. For Slurm runs it queries the recorded
job IDs through `sacct` and `squeue`.

Lock records may be stale, and existing files may be partial or from earlier
runs. Local processes are not inspected, so an unfinished local log cannot
distinguish a running pipeline from an interrupted one. Status inspection does
not unlock or modify the run.
