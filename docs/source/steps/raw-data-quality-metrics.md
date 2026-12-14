# Raw data quality metrics

## Overview

Raw data quality metrics and plots are useful for determining if the quality of the
recorded data is sufficient for accurate spike sorting. They provide scalar-valued
statistics which describe the noise in the recording, and it's spread across channels,
alongside plots of the noise and frequency power for visual inspection.

These metrics are based on the [IBL spike-sorting white paper](https://doi.org/10.6084/m9.figshare.19705522)
and are computed by SpikeInterface.

## Outputs

They key outputs of the data quality metrics are:

### RMS per channel.

This is the root mean squared (RMS) for the signal for each channel, which can be interpreted
as the noise floor. Spikes smaller than this value will be difficult to detect.
Standard for NP probes (XXX) and others (XXX).

This and the RMS spread is computed from non-conseuctive chunks sampled from the data.

### RMS spread over channels

This is a measure of how different the RMS is across all channels. Ideally, the
RMS of the recording channels will be similar across the probe (although this
may depend on where the probe is inserted in the brain). Ideally, the ratio
of 10-90 RMS to the average RMS across channels would not be more than XXX.
Alone this may not indicate a problem but large spread across channels would
warrant a closer look at the raw traces, RMS plots and PSD and sorting output.
This is especially important in case sections of the probe have large RMS and poor results.

### Rolling RMS Plots

This plot is for visual inspection of the recording RMS, from consecutive chunks. This is useful
for identifying time periods of the recording where the noise might be transiently
high. It can be compaerd against amplitude plots in manual curation of sorting outputs
to explain why low-amplitude spikes form units may be missing, or periods where drift correction
did not perform well.

### Channel x Frequency PSD Plot

The power spectral density (PSD) plot shows how signal power is
distributed across frequencies for each channel. It complements
RMS: channels with similar overall amplitudes can have very different frequency content.

Look for narrow frequency bands that may indicate periodic interference,
unusually broad increases in power, and channels whose spectra differ
markedly from their neighbours. Comparing raw and preprocessed views
also helps assess how filtering and referencing change the signal.

Because the PSD averages sampled chunks, it summarizes frequency
content rather than showing when a disturbance occurred.

### Sampled RMS and power spectral density

Short chunks are sampled uniformly across the recording. By default, 30 chunks
of one second are used. For each channel, the step computes the RMS after
subtracting the chunk's mean, then takes the median across chunks. The 10th and
90th percentiles of these channel medians summarize amplitude variation across
the probe.

The step also averages Hann-windowed periodograms from the sampled chunks to
estimate the power spectral density (PSD) for each channel. The PSD plots show
how signal power is distributed across frequencies.

### Rolling RMS

Rolling RMS uses consecutive windows across the recording, three seconds long
by default, to show changes in amplitude over time. Unlike the sampled metrics,
this requires processing the full recording. The current implementation computes
it for the preprocessed AP view by default; `quick_metrics_only` skips it.

### Raw and preprocessed views

Metrics are computed for both the raw AP recording and a preprocessed view.
Currently, SpikeInterface creates this view using a 300 Hz high-pass filter and
common median reference. It does not use the pipeline's configured preprocessing
steps. Separate LFP inputs and spike-rate metrics are not currently supported.

## Inputs

- A single-segment AP recording for one session and shank, loaded from the input
  data step's recording JSON and metadata YAML.
- The `raw_data_quality_metrics` config section.
- Bad-channel results, when [bad-channel detection](pipeline-steps.md) is enabled.

Detected bad channels are removed before computing either view. When
`combine_sessions` is enabled, the union of bad channels across the included
sessions is removed. Metrics are still computed separately for each session.

## Outputs

| File | Contents |
| --- | --- |
| `raw_ap_recording.csv` | RMS summaries for the raw AP recording. |
| `preprocessed_ap_recording.csv` | RMS summaries for the preprocessed AP view. |
| `raw_data_quality_metrics_seg_0.png` | Quality plots for the recording's only segment. |

See {ref}`Raw data quality metrics <outputs-raw-data-quality-metrics>` and
{ref}`Raw data quality plots <outputs-raw-data-quality-plots>` for more details.
