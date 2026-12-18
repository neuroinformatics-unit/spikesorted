"""Repository-specific checks, run by the `custom-hooks` pre-commit hook.

Each check yields a line number and message for every problem it finds.
Problems are printed as `path:line: message`, and the script exits with
status 1 if there are any.
"""

import collections.abc
import pathlib
import sys


def check_step_module_name(
    path: pathlib.Path,
) -> collections.abc.Iterator[tuple[int, str]]:
    """Flag modules named `step.py` or `steps.py`.

    Step modules should say which step they hold, such as
    `bad_channel_detection_step.py`.

    Parameters
    ----------
    path
        Path of the file, relative to the repository root.

    Returns
    -------
    problems
        A single problem on line 1 if the module name is not allowed.
    """
    if path.name in ("step.py", "steps.py"):
        yield (
            1,
            f"rename {path.name}: name step modules after the step, "
            "e.g. bad_channel_detection_step.py",
        )


CHECKS = (check_step_module_name,)


def main(paths: list[str]) -> int:
    """Run every check on the given files.

    Parameters
    ----------
    paths
        Files passed by pre-commit, relative to the repository root.

    Returns
    -------
    exit_code
        1 if any check found a problem, otherwise 0.
    """
    found_problem = False

    for path in map(pathlib.Path, paths):
        if path.suffix != ".py":
            continue

        for check in CHECKS:
            for line, message in check(path):
                print(f"{path.as_posix()}:{line}: {message}")
                found_problem = True

    return 1 if found_problem else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
