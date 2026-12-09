The IBL approach uses the [IBL preprocessing steps](https://doi.org/10.6084/m9.figshare.19705522.v2), including:

- Saturation detection and removal
- High-pass spatial filtering
- Bad channel interpolation

For Neuropixels 2.0, replace `<USER_SUPPLIED_THRESHOLD_UV>` in the downloaded
config with a numeric `saturation_threshold_uV` appropriate for your recording,
in microvolts, before running the pipeline. The placeholder is not a supported
config value. Automatic threshold lookup from metadata is not implemented.
