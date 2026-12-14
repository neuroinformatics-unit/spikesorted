# Run spikesorted through the Python API

## Inspect a local or Slurm run

```python
from spikesorted import show_last_run, show_status

output_path = "derivatives/sub-001"
show_status(output_path)
show_last_run("postprocessing", output_path=output_path)
```

`show_status` reports the latest run's outcome. For that run, `show_last_run`
prints the selected step's Slurm job logs or the full workflow log for local
execution.

## Inspect a Slurm job

Use the Slurm job ID from Snakemake's submission message to read the job's
log or inspect an error after a failure.

```python
from spikesorted import show_error, show_log

show_log(4473178, output_path="derivatives/sub-001")
show_error(4473178, output_path="derivatives/sub-001")
```
