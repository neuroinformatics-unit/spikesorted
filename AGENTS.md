# Repository instructions

## Documentation and tests

- Do not create, modify or delete documentation or tests unless explicitly
  requested by the user.
- Do not create standalone notes, plans, reports or summary files
  unless the user explicitly requests them. This includes files such as
  `DEPLOYMENT.md`, `IMPLEMENTATION.md`, and `SUMMARY.md`.
- Put requested documentation updates in existing relevant documentation.
- Report work completed, verification results, and next steps in the chat rather
  than adding repository files for them.
- When documentation pages are explicitly requested, follow the existing docs
  structure and keep additions within the requested scope.

## Keep scope explicit

- Only add backward compatibility when explicitly requested or when a change
  would otherwise break an existing, versioned release.
- Only add behaviour specifically requested by the user. Do not add execution
  policies, defaults, configuration handling, or refactoring on your own.
- Make the smallest necessary change and preserve the user's design decisions.
- Job/parallelism settings belong at the higher orchestration level; do not
  inject them into step detection kwargs unless explicitly requested.
- Do not add guards or defensive validation unless the user specifically asks.

## Whitespace and readability

- Follow the whitespace style used in the surrounding code and the rest of
  the repository.
- Use blank lines to separate concepts and logical stages, keeping related
  statements together. Avoid large, dense blocks of code.
- Apply the same spacing to docstring examples so each stage is easy to scan.

## Repository layout

- Use `src/spikesorted/` for Python source; keep `pyproject.toml`, `tests/`, and
  `docs/` at repository root. Run development commands from repository root.

## Skills and checks

- Before starting a task, check `agents/skills/` for a matching `SKILL.md` and
  follow it (for example, `docstrings`, `comments` and `naming`).
- Across Python and Snakemake, import modules and qualify functions, classes
  and constants at the point of use. Apply this to SpikeSorted itself, the
  standard library and third-party packages. For example, use
  `from spikesorted.utils import load_recording as recording_io` and call
  `recording_io.load_recording(...)`.
- Keep public re-exports in `__init__.py` and preserve deferred imports.
  Follow `agents/skills/imports/SKILL.md` for module aliases and cases where
  a package shadows a module with a function.
- Repository-specific lint checks are in `agents/lint/custom_hooks.py` and run
  as the `custom-hooks` pre-commit hook
  (`pre-commit run custom-hooks --all-files`).
- After editing files, run `pre-commit run --files <changed files>` and fix
  what it reports before finishing the task.
