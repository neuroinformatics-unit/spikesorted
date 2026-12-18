"""Recording checks owned by the input-data step."""

from __future__ import annotations

import typing

import spikeinterface.core as sic

from spikesorted.validation import rule_name_validation as rules

if typing.TYPE_CHECKING:
    from spikesorted.validation import config_validation

# Preprocessing steps that read channel locations whatever their options.
PROBE_PREPROCESSING_STEPS = (
    "interpolate_bad_channels",
    "highpass_spatial_filter",
    "correct_motion",
    "depth_order",
    "directional_derivative",
    "average_across_direction",
)


def check_recording_requirements(
    recording: sic.BaseRecording,
    session_name: str,
    pipeline_config: config_validation.Config,
    last_step_name: str | None,
) -> None:
    """Raise when a recording lacks something the steps to run need.

    Run when the workflow loads, so that a recording without a probe, sample
    shifts or scaling to microvolts stops the pipeline before any job is
    submitted, rather than partway through.

    Parameters
    ----------
    recording
        The session's full recording.
    session_name
        Name of the session, for the error message.
    pipeline_config
        The loaded pipeline configuration.
    last_step_name
        The latest step requested through ``--until``, or None when the
        complete workflow runs. Steps after it are not checked.
    """
    check_num_segments(recording, session_name)

    if recording.has_probe() and len(recording.get_probes()) > 1:
        raise ValueError(
            f"The recording for session {session_name} contains multiple probes. "
            "SpikeSorted supports only one probe per recording."
        )

    step_names = _get_step_names_to_run(pipeline_config, last_step_name)

    problems = []

    if not recording.has_probe():
        probe_step_names = _get_steps_requiring_probe(pipeline_config, step_names)

        if len(probe_step_names) > 0:
            problems.append(
                "It has no probe (channel locations), which is needed by: "
                f"{', '.join(probe_step_names)}. Pass a probeinterface .json "
                "or .prb file with --probe-path (probe_path in run_spikesorted())."
            )

    needs_sample_shift = (
        "preprocessing" in step_names
        and "phase_shift" in pipeline_config["preprocessing"]
    )
    if needs_sample_shift and (
        "inter_sample_shift" not in recording.get_property_keys()
    ):
        problems.append(
            "It has no 'inter_sample_shift' property, which is needed by: "
            "preprocessing.phase_shift. Remove phase_shift from the config if "
            "the channels are sampled at the same time."
        )

    if not recording.has_scaleable_traces():
        scaling_step_names = _get_steps_requiring_scaling(pipeline_config, step_names)

        if len(scaling_step_names) > 0:
            problems.append(
                "It has no gain to convert its traces to microvolts, which is "
                f"needed by: {', '.join(scaling_step_names)}."
            )

    if len(problems) > 0:
        problem_lines = "\n".join(f"- {problem}" for problem in problems)

        raise ValueError(
            f"The recording for session {session_name} cannot run the "
            f"configured steps:\n{problem_lines}\n"
            "Otherwise, remove the steps from the config or stop before them "
            "with --until."
        )


def check_num_segments(recording: sic.BaseRecording, session_name: str) -> None:
    """Require one segment before preparing input data.

    Parameters
    ----------
    recording
        The session's full recording.
    session_name
        Name of the session, for the error message.
    """
    if recording.get_num_segments() != 1:
        raise ValueError(
            f"Only single-segment recordings are supported; "
            f"session {session_name} has "
            f"{recording.get_num_segments()} segments."
        )


def _get_step_names_to_run(
    pipeline_config: config_validation.Config, last_step_name: str | None
) -> list[str]:
    """Return the configured steps up to and including the last step to run.

    Parameters
    ----------
    pipeline_config
        The loaded pipeline configuration.
    last_step_name
        The latest step requested through ``--until``, or None when the
        complete workflow runs.

    Returns
    -------
    step_names
        The steps with a section in the config, in pipeline order.
    """
    ordered_step_names: tuple[str, ...]
    if last_step_name is None:
        ordered_step_names = rules.PIPELINE_STEP_NAMES
    else:
        last_step_index = rules.PIPELINE_STEP_NAMES.index(last_step_name)
        ordered_step_names = rules.PIPELINE_STEP_NAMES[: last_step_index + 1]

    return [name for name in ordered_step_names if name in pipeline_config]


def _get_steps_requiring_probe(
    pipeline_config: config_validation.Config, step_names: list[str]
) -> list[str]:
    """Return the steps to run that need channel locations.

    Parameters
    ----------
    pipeline_config
        The loaded pipeline configuration.
    step_names
        The configured steps that will run.

    Returns
    -------
    probe_step_names
        The steps needing a probe, with preprocessing steps named as
        ``preprocessing.<step>``.
    """
    probe_step_names = []

    if _uses_coherence_bad_channel_detection(pipeline_config, step_names):
        probe_step_names.append("bad_channel_detection")

    if "preprocessing" in step_names:
        for name, step_kwargs in pipeline_config["preprocessing"].items():
            uses_local_neighbours = (
                name == "common_reference" and step_kwargs.get("reference") == "local"
            ) or (name == "whiten" and step_kwargs.get("mode") == "local")

            if name in PROBE_PREPROCESSING_STEPS or uses_local_neighbours:
                probe_step_names.append(f"preprocessing.{name}")

    # Every supported sorter reads channel locations, as do the sparsity and
    # location extensions of postprocessing.
    for name in ("sorting", "postprocessing"):
        if name in step_names:
            probe_step_names.append(name)

    return probe_step_names


def _get_steps_requiring_scaling(
    pipeline_config: config_validation.Config, step_names: list[str]
) -> list[str]:
    """Return the steps to run that read traces in microvolts.

    Parameters
    ----------
    pipeline_config
        The loaded pipeline configuration.
    step_names
        The configured steps that will run.

    Returns
    -------
    scaling_step_names
        The steps needing the recording's gain to microvolts.
    """
    scaling_step_names = []

    if _uses_coherence_bad_channel_detection(pipeline_config, step_names):
        scaling_step_names.append("bad_channel_detection")

    for name in ("raw_data_quality_metrics", "artifact_detection"):
        if name in step_names:
            scaling_step_names.append(name)

    return scaling_step_names


def _uses_coherence_bad_channel_detection(
    pipeline_config: config_validation.Config, step_names: list[str]
) -> bool:
    """Return whether bad channel detection will run with ``coherence+psd``.

    The ``std`` and ``mad`` methods need neither channel locations nor
    traces in microvolts.

    Parameters
    ----------
    pipeline_config
        The loaded pipeline configuration.
    step_names
        The configured steps that will run.

    Returns
    -------
    uses_coherence
        Whether the ``coherence+psd`` method will run.
    """
    if "bad_channel_detection" not in step_names:
        return False

    detection_method = pipeline_config["bad_channel_detection"]["method"]

    return detection_method == "coherence+psd"
