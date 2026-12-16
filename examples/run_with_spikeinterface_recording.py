from pathlib import Path

import spikeinterface as si
import spikeinterface.extractors as se

import spikesorted

root_path = Path(__file__).parent
rawdata_path = root_path / "data" / "neuropixels-2010-spikeglx" / "rawdata"
config_path = root_path / "example_pipeline.yaml"
derivatives_path = root_path / "derivatives"

# At this stage, you can edit the recordings,
# e.g. concatenate runs, or attach a probe.
session_path = rawdata_path / "sub-001" / "ses-001"

run1_rec = se.read_spikeglx(session_path / "ephys" / "run1", stream_name="imec0.ap")
run2_rec = se.read_spikeglx(session_path / "ephys" / "run2", stream_name="imec0.ap")

concatenated_rec = si.concatenate_recordings([run1_rec, run2_rec])

# We must save the metadata for this recording, to pass it to spikesorted
concatenated_rec_path = session_path / "cocat-rec.json"
concatenated_rec.dump_to_json(concatenated_rec_path)

# just show saving the file for now.

# TODO
# 1) finish this example with the saving approach
# 2) add a page to the website on using the CLI (and API)

spikesorted.run_spikesorted(
    recordings=concatenated_rec_path,
    config_path=config_path,
    output_path=derivatives_path / "sub-001",
    n_jobs_local=1,
)
