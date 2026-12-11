---
name: imports
description: Keep the origin of library functions visible when adding or refactoring imports in spikesorted.
---

# Module-qualified imports

- Import SpikeInterface modules and qualify their functions, classes and constants.
  Use `import spikeinterface as si` and `si.load(...)`, rather than
  `from spikeinterface import load` and `load(...)`.
- Use the relevant submodule for functionality outside the core API. Reuse the
  repository aliases: `spre` for preprocessing, `se` for extractors, `ss` for
  sorters, `sw` for widgets, `sqc` for qualitycontrol, `sqm` for metrics,
  and `sic` for core types. Avoid the broad `spikeinterface.full` import.
- A direct class import is appropriate when a public function shadows its
  module, as with `CommonReferenceRecording`; do not add dynamic imports just
  to qualify that class.
- Prefer module-qualified calls for other library functions when a bare name
  obscures its origin. This does not require replacing familiar type imports
  such as `Path`, typing names, or repository step classes.
- Preserve imports inside functions or `TYPE_CHECKING` blocks where they are
  intentionally deferred. Update references alongside imports, including
  annotations and examples, and verify that the module exports each name.
