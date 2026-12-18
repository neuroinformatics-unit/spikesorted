# Run spikesorted through the Python API

`spikesorted` can be run directly in Python (as well as 
through the [command line]().

You can use it to run the full pipeline, dispatch SLURM jobs and
check the pipeline progress.

A benefit of working directly in Python is `SpikeInterface` recordings
can be edited before passing them to the `spikesorted` pipeline..
For example, you may want to concatente indivudal runs, or visualise
and attach a custom probe.

## Use the Python API to run a recording on disk

To run the pipeline through the Python API, you can pass the
path to your recording(s), the pipeline config file and
the output path

When the NeuroBlueprint-formatted `ses-<id>` is used in the
path, the output session name will be automatically inferred.
Otherwise, pass the recording path along with the output session
name as a tuple e.g. `recordings=(path, "my-session-name")`.

```python
import pathlib
import spikesorted

if __name__ == "__main__":
    exit_code = spikesorted.run_spikesorted(
        recordings="my-project/data/sub-001/ses-001/ephys",
        config_path="my-project/np-standard-kilosort4.yaml",
        output_path="my-project/data/derivatives/sub-001",
        n_jobs_local=4,
    )
```

## Work with a SpikeInterface recording and pass it to `spikesorted`

Often, you may want to work with the recordings before passing them
to the `spikesorted` pipeline. 

To do this, you can load and work with SpikeInterface recordings in the usual way.
Once you are finished, you simply need to write the spikeinterface recording
metadata to disk, and pass this to `spikesorted` (writing only the metadata
is fast and takes minimal space on disk).

```python
import pathlib
import spikeinterface as si
import spikeinterface.extractors as se
import spikesorted

session_path = pathlib.Path("/data/sub-001/ses-001")

run_1 = se.read_spikeglx(session_path / "ephys" / "run1", stream_name="imec0.ap")
run_2 = se.read_spikeglx(session_path / "ephys" / "run2", stream_name="imec0.ap")

recording = si.concatenate_recordings([run_1, run_2])

metadata_path = session_path / "concatenated-recording.json"
recording.dump_to_json(metadata_path, include_properties=True)

if __name__ == "__main__":
    exit_code = spikesorted.run_spikesorted(
        recordings=[(metadata_path, "ses-001")],
        config_path="np-standard-kilosort4.yaml",
        output_path="/data/derivatives/sub-001",
    )
```


## Running SLURM and checking jobs through the Python API

The Python API can also be used to start and track SLURM jobs.

To run with SLURM, pass a SLURM-file configuration to `run_spikesorted`.

```python
import pathlib
import spikesorted

output_path = pathlib.Path("/ceph/project/derivatives/sub-001")

if __name__ == "__main__":
    exit_code = spikesorted.run_spikesorted(
        recordings=[("/ceph/project/rawdata/sub-001/ses-001/ephys", "ses-001")],
        config_path="np-standard-kilosort4.yaml",
        output_path=output_path,
        slurm="default-slurm-swc.yaml",
    )
```

You can then use the status and checking functions to track the progress of the runs.

```python
import spikesorted

output_path = "/ceph/project/derivatives/sub-001"

spikesorted.status(output_path)
spikesorted.show_last_run("sorting", output_path=output_path)

# Replace this with a Slurm job ID reported by the run.
job_id = 4461771
spikesorted.show_log(job_id, output_path=output_path)
spikesorted.show_error(job_id, output_path=output_path)
```
