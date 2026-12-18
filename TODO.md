- TODO: reject multi-segment recordings; only one segment per recording is supported. Memory estimates may assume one segment (not one session).
- TODO: validate that sampling frequency and channel count match across all recordings/shanks; memory estimation currently assumes they are identical.
- TODOC: the convention is that each step will loop over all sessions and shanks provided. To parallelize, handle this at the level above.
- TODO: for low channel count config e..g 32 don't use this bad channel detection method
- TODO: Carry over relevant SLURM settings from SpikeWrap, keeping execution settings separate from PipelineConfig.
- Replace folder entries in `get_output_filepaths()` with the actual output
  files for artifact detection, raw-data quality metrics, preprocessing,
  combine sessions, sorting, and postprocessing. Update their Snakemake
  outputs and downstream inputs accordingly.
- TODO: Fully specify and validate every pipeline config section, including all
  nested options, required fields, supported values, types, ranges, and
  incompatible combinations. Validate config-only requirements before launching
  Snakemake; keep recording-dependent checks in the steps.
- TODO: Improve Pydantic error messages for users. Show clear option paths and
  plain-language messages, e.g. "'artifct_detection' is not recognised", without
  internal error codes, input dumps, documentation links, or config-error
  tracebacks.
- TODO: Raw-data quality metrics should use
  `max(num_chunks, num_available_chunks)` for the chunk count.
- TODO: For raw-data quality metrics after preprocessing, use the user's
  configured preprocessing instead of the default 300 Hz high-pass filter
  and common median reference.
- TODO: Consider renaming `bad_channel_detection` to `detect_bad_channels`
  to match the SpikeInterface function name.
- TODO: Revisit the Config specification's Output layout section, explaining
  the fixed folder layout, subject-level `output_path` and session-union paths.
- TODO: Extract the common-referencing parent-chain check into a shared
  preprocessing-history helper. Consider expanding it to inspect saved
  provenance, multiple source recordings and other preprocessing transformations.
- TODO: Restore Config documentation for saving preprocessed recordings,
  covering `save_preprocessed_copy`, mutually exclusive save locations and
  dependence on raw data when no copy is saved.
- TODO: Restore Config documentation for session combination, covering
  concatenation order, per-shank outputs, boundary plots and saving the result.
- TODO: Support `artifact_detection.saturation.saturation_threshold_uV:
  from_metadata` by resolving the threshold from recording/probe metadata before
  calling SpikeInterface. Until implemented, users must supply a numeric
  threshold in microvolts.
- Add a test that compares `PIPELINE_STEP_NAMES` in `rule_name_validation.py`
  with the rule names declared in `src/spikesorted/workflow/*.smk` and flags
  missing, extra or duplicate names.
