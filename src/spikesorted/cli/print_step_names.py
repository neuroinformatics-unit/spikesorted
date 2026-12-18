"""List the pipeline steps accepted by --until."""

import argparse

from spikesorted.validation import rule_name_validation as rules

NAME = "print-step-names"
HELP = f"""\
  spikesorted {NAME}
      List the step names --until accepts."""


def run(print_arguments: list[str]) -> int:
    """Print the pipeline's step names, in the order the steps run.

    These are the names ``--until`` accepts.

    Parameters
    ----------
    print_arguments
        The command-line arguments after ``print-step-names``.

    Returns
    -------
    exit_code
        Zero once the names are printed.

    Examples
    --------
    .. code-block:: console

        spikesorted print-step-names
    """
    print_parser = argparse.ArgumentParser(
        prog=f"spikesorted {NAME}",
        description="Print the pipeline's step names, in the order the steps run.",
    )
    print_parser.parse_args(print_arguments)

    for step_name in rules.PIPELINE_STEP_NAMES:
        print(step_name)

    return 0
