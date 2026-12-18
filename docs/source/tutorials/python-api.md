# Python API

You can use the Python API to run the full pipeline, submit Slurm jobs
and check their progress. You can also run `spikesorted` from the
[command line](command-line.md).

When running in Python, you can use [SpikeInterface](https://spikeinterface.readthedocs.io/)
to prepare recordings before passing them to `spikesorted`. For example,
you can concatenate individual runs, visualise your recording or attach
a custom probe.

## Set up a project

Pass the path to your existing project folder to copy the default pipeline config.

```python
import spikesorted

spikesorted.setup_project(project_path="/path/to/my-project")
```

Add `slurm=True` to also copy the default Slurm profile. At SWC, use
the following instead.

```python
spikesorted.setup_project_swc(
    project_path="/ceph/project/my-project",
    slurm=True,
)
```

If you omit `project_path`, setup uses the current working directory.
You can edit the YAML files freely. Setup keeps existing files by default.

You can also [set up your project from the command line](command-line.md#prepare-a-project).

## Run recordings from disk

For a recording on disk, supply these arguments to `spikesorted.run_spikesorted`.

- **Recording** (`recordings`): the path to your recording, or a list of paths for multiple sessions.
- **Pipeline config** (`config_path`): the YAML file that specifies the steps and sorter.
- **Output folder** (`output_path`): where to save results for this subject.

If a path contains exactly one [NeuroBlueprint](https://neuroblueprint.neuroinformatics.dev/latest/specification.html)-formatted session name (`ses-<id>`),
`spikesorted` uses it to name the output folder for that session.

Otherwise, pass a list of `(path, session_name)` pairs.

For a single recording,
use `recordings=[(path, "my-session-name")]`.

```python
import spikesorted

exit_code = spikesorted.run_spikesorted(
    recordings="/path/to/my-project/rawdata/sub-001/ses-001/ephys",
    config_path="/path/to/my-project/np-standard-kilosort4.yaml",
    output_path="/path/to/my-project/derivatives/sub-001",
    n_jobs_local=4,
)
```

:::{warning}
When running on Windows with multiple jobs, place the `run_spikesorted` call inside:

```python
if __name__ == "__main__":
    spikesorted.run_spikesorted(...)
```
:::

## Prepare recordings with SpikeInterface

If a session spans several runs, you can concatenate them in SpikeInterface
and pass the recording metadata to `spikesorted`.

This example joins two SpikeGLX runs and saves the metadata to a small JSON
file. The raw data stays in place, so the pipeline still needs access to
the original files.

```python
import pathlib

import spikeinterface as si
import spikeinterface.extractors as se
import spikesorted

project_path = pathlib.Path("/path/to/my-project")
session_path = project_path / "rawdata/sub-001/ses-001"

run_1 = se.read_spikeglx(session_path / "ephys" / "run1", stream_name="imec0.ap")
run_2 = se.read_spikeglx(session_path / "ephys" / "run2", stream_name="imec0.ap")

concat_recording = si.concatenate_recordings([run_1, run_2])

metadata_path = session_path / "concatenated-recording.json"
concat_recording.dump_to_json(metadata_path, include_properties=True)

exit_code = spikesorted.run_spikesorted(
    recordings=[(metadata_path, "ses-001")],
    config_path=project_path / "np-standard-kilosort4.yaml",
    output_path=project_path / "derivatives/sub-001",
)
```

## Run with Slurm

To run on Slurm, pass the path to your Slurm profile using the `slurm`
argument. This example uses the SWC profile.

```python
import pathlib

import spikesorted

project_path = pathlib.Path("/ceph/project/my-project")
output_path = project_path / "derivatives/sub-001"

exit_code = spikesorted.run_spikesorted(
    recordings=project_path / "rawdata/sub-001/ses-001/ephys",
    config_path=project_path / "np-standard-kilosort4.yaml",
    output_path=output_path,
    slurm=project_path / "default-slurm-swc.yaml",
)
```

## Inspect Slurm progress and logs

To check progress while the pipeline runs, open a second Python session.
Use `status()` to find job IDs and `show_last_run()` to inspect a step’s logs.

For an individual Slurm job, use `show_log()` to read the log or `show_error()`
to extract the error if the job failed. These functions mirror the
[CLI commands](command-line.md#inspect-slurm-progress-and-logs) `show-log` and `show-error`.

```python
import spikesorted

output_path = "/ceph/project/my-project/derivatives/sub-001"

spikesorted.status(output_path)
spikesorted.show_last_run("sorting", output_path=output_path)

# Replace this with a Slurm job ID reported by the run.
job_id = 4461771
spikesorted.show_log(job_id, output_path=output_path)
spikesorted.show_error(job_id, output_path=output_path)
```
