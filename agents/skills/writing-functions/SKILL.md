---
name: writing-functions
description: Design functions and methods in spikesorted when adding them or substantially changing their responsibilities or interfaces.
---

# Writing functions

## Search before adding

- Search for similar behaviour, not only the proposed function name. Read
  candidate implementations and their callers before adding another helper.
- Reuse an existing function when its responsibility fits. Extend it only when
  the new behaviour belongs to that same responsibility and existing callers
  retain their intended behaviour.

## Keep responsibilities clear

- Give each function a clear purpose. Separate path selection, file loading,
  metadata validation and orchestration when they have distinct reasons to
  change. Keep cohesive logic together; do not split it just to reduce length.
- Accept the specific paths or values needed instead of an entire config or
  step object when the additional context is unnecessary.
- Reuse authoritative definitions of paths, constants and validation rules.
  Output paths belong to the producing step's `get_output_filepaths()`;
  consumers and loaders should use those definitions.

## Extract shared behaviour deliberately

- Extract repeated logic when it represents the same responsibility and should
  change together. Similar syntax alone is not a reason to share a helper.
- Avoid combining unrelated cases behind flags. For example, a CSV loader can
  read IDs and restore their dtype, while a union loader checks session metadata
  and calls the CSV loader. Selecting their paths belongs to the caller.
- Add only arguments and options needed by current callers. Remove obsolete
  arguments and branches when narrowing a function's responsibility.
- Keep helpers near the code they serve; do not put unrelated responsibilities
  into a general utilities module for convenience.

## Review the result in context

- Read the affected callers again. The function should make their dependencies
  and decisions easier to follow, without hiding required behaviour.
- When responsibilities change, update the name, callers, docstrings and any
  affected CLI help together. Keep unrelated refactoring outside the task.
- Follow the existing naming, docstrings, loops and refactoring skills for their
  respective conventions.
