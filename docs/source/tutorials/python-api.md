# Run spikesorted through the Python API

The Python API works similarly to the CLI and takes all the same arguments. 

You can use it to run the full pipeline, dispatch SLURM jobs and
check the pipeline progress.

One additional benefit of the Python API is that it can be used to
work with your recordings prior to passing them to `spikesorted`. 
For example, you may want to concatente indivudal runs, or visualise
and attach a custom probe.

To do this, you can store any SpikeInterface in it's json metadata
format, then pass it to `spikesorted`. 

## Use the Python API to run a recording on disk


## Work with a SpikeInterface recording and pass it to `spikesorted`


## Running SLURM and checking jobs through the Pythin API