"""Run every pipeline step on the two-session SpikeGLX mock project."""

import pathlib
import subprocess
import sys

from spikesorted.steps import (
    bad_channel_union_step,
    combine_sessions_step,
    input_data_step,
    postprocessing_step,
    preprocessing_step,
    raw_data_quality_metrics_step,
)
from spikesorted.steps.artifact_detection import artifact_detection_step
from spikesorted.steps.bad_channel_detection import bad_channel_detection_step
from spikesorted.steps.sorting import sorting_step


def test_full_pipeline(tmp_path):
    """Run the installed CLI and check every step's declared outputs."""
    data_path = pathlib.Path(__file__).parents[1] / "data"
    subject_path = data_path / "neuropixels-2010-spikeglx" / "rawdata" / "sub-001"
    session_paths = [subject_path / name for name in ("ses-001", "ses-002")]
    for session_path in session_paths:
        assert session_path.is_dir(), (
            "Run python tests/data/fetch_test_data.py to prepare the mock project."
        )

    output_path = tmp_path / "derivatives" / "sub-001"
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "spikesorted.cli",
            "--sessions",
            *(str(path) for path in session_paths),
            "--config-path",
            str(data_path / "smoke_pipeline.yaml"),
            "--output-path",
            str(output_path),
            "--n-jobs-local",
            "1",
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=600,
    )
    assert result.returncode == 0, result.stdout + result.stderr

    expected_paths = []
    shank_ids = set()
    for session_path in session_paths:
        session_shanks = input_data_step.InputDataStep.get_shank_ids(session_path)
        assert session_shanks
        shank_ids.update(session_shanks)
        for shank_id in session_shanks:
            for step_class in (
                input_data_step.InputDataStep,
                bad_channel_detection_step.BadChannelDetectionStep,
                raw_data_quality_metrics_step.RawDataQualityMetricsStep,
                artifact_detection_step.ArtifactDetectionStep,
                preprocessing_step.PreprocessingStep,
            ):
                expected_paths.extend(
                    step_class.get_output_filepaths(
                        output_path, session_path.name, shank_id
                    )
                )

    for shank_id in sorted(shank_ids):
        for step_class in (
            bad_channel_union_step.BadChannelUnionStep,
            combine_sessions_step.CombineSessionsStep,
        ):
            expected_paths.extend(
                step_class.get_output_filepaths(output_path, shank_id)
            )

        for step_class in (
            sorting_step.SortingStep,
            postprocessing_step.PostprocessingStep,
        ):
            expected_paths.extend(
                step_class.get_output_filepaths(
                    output_path,
                    combine_sessions_step.CombineSessionsStep.combined_session_name,
                    shank_id,
                )
            )

    for output in expected_paths:
        assert output.exists(), f"Missing pipeline output: {output}"
        if output.is_file():
            assert output.stat().st_size > 0, f"Empty pipeline output: {output}"
        else:
            assert any(output.iterdir()), f"Empty pipeline output folder: {output}"
