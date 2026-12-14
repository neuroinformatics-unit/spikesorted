# Artifact detection

## Overview

This optional step identifies periods containing saturation artifacts in each
session's raw recording, separately for each shank. It uses SpikeInterface's
`detect_artifact_periods()` with the `saturation` method, before preprocessing.

Detection records the affected intervals. The subsequent preprocessing step
uses these intervals through `silence_periods` to replace the affected data
according to the chosen mode. Detection itself does not silence the recording.

The original specification also describes detecting other artifact classes from
a filtered recording. Currently, this pipeline implements saturation detection
only; envelope detection is not supported.

## Inputs

- A single-segment recording for one session and shank, loaded from the input
  data step's recording JSON and metadata YAML.
- An `artifact_detection` config section containing `saturation` settings.
- Bad-channel results, when [bad-channel detection](pipeline-steps.md) is enabled.

Detected bad channels are removed before artifact detection. When
`combine_sessions` is enabled, the union of bad channels across the included
sessions is removed. Artifact detection still runs separately for each session.

## Outputs

The step always writes two files, including when no artifacts are detected.

### `event_periods.csv`

One row per detected period:

| Column | Contents |
| --- | --- |
| `start_sample_index` | Start of the period in recording samples. |
| `end_sample_index` | End of the period in recording samples. |
| `start_time` | Corresponding start time in seconds. |
| `stop_time` | Corresponding stop time in seconds. |
| `label` | `SATURATION` for the currently supported detection method. |

When no artifacts are detected, the CSV contains its column headers and no
data rows. Preprocessing reads this file to obtain the periods to silence.

### `artifact_detection_report.png`

A single report image shows the total number of detected periods and traces
around up to six examples, selected evenly across the ordered detections.
Highlighted regions mark the detected intervals. The examples use a shared
window width based on the longest selected artifact, allowing their durations
to be compared.

If no artifacts are detected, the report instead states **No artifacts detected**.
The report therefore has a predictable filename and is available after every
successful run.

## Checks

Config validation requires saturation settings with an explicit numeric
`saturation_threshold_uV`, checks SpikeInterface argument types and rejects
unsupported settings, including envelope detection, before any jobs run.
Config validation requires `artifact_detection` and
`preprocessing.silence_periods` to be configured together. When using a
bad-channel union, its contributing sessions must match the current session list.

See the [config specification](../specification/config.md#artifact-detection)
for this step's configuration section.
