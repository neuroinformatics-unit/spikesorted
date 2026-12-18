"""Handle both spikesorted project setup commands."""

import argparse
import pathlib
import shutil
import warnings

DEFAULT_CONFIGS_PATH = pathlib.Path(__file__).parents[1] / "configs" / "defaults"

DEFAULT_PIPELINE_CONFIG_NAME = "np-standard-kilosort4.yaml"
DEFAULT_SLURM_CONFIG_NAME = "default-slurm.yaml"
DEFAULT_SWC_SLURM_CONFIG_NAME = "default-slurm-swc.yaml"

NAME = "setup-project"
HELP = f"""\
  spikesorted {NAME} [--slurm] [--overwrite]
      Copy the pipeline config. Add --slurm for CPU jobs with GPU sorting."""

SWC_NAME = "setup-project-swc"
SWC_HELP = f"""\
  spikesorted {SWC_NAME} [--slurm] [--overwrite]
      Copy the pipeline config. Add --slurm for the SWC GPU profile."""


def run(setup_arguments: list[str]) -> int:
    """Copy the pipeline config and optionally the default Slurm profile.

    The pipeline can then be run from that folder without ``--config-path``.
    The Slurm config runs jobs on the ``cpu`` partition and sorting on the
    ``gpu`` partition.

    Parameters
    ----------
    setup_arguments
        The command-line arguments after ``setup-project``.

    Returns
    -------
    exit_code
        Zero once the configs are copied.

    Examples
    --------
    .. code-block:: console

        spikesorted setup-project
    """
    return _copy_default_configs(setup_arguments, NAME, DEFAULT_SLURM_CONFIG_NAME)


def run_swc(setup_arguments: list[str]) -> int:
    """Copy the pipeline config and optionally the SWC Slurm profile.

    They are copied into the current folder, like ``setup-project``.

    Parameters
    ----------
    setup_arguments
        The command-line arguments after ``setup-project-swc``.

    Returns
    -------
    exit_code
        Zero once the configs are copied.

    Examples
    --------
    .. code-block:: console

        spikesorted setup-project-swc --slurm
    """
    return _copy_default_configs(
        setup_arguments, SWC_NAME, DEFAULT_SWC_SLURM_CONFIG_NAME
    )


def _copy_default_configs(
    setup_arguments: list[str], command_name: str, slurm_config_name: str
) -> int:
    """Copy the pipeline config and, with ``--slurm``, the selected Slurm profile.

    A config that already exists in the current folder is left as it is,
    with a warning, so a Slurm profile can be added to a project later
    without replacing an edited pipeline config. Pass ``--overwrite`` to
    replace existing files.

    Parameters
    ----------
    setup_arguments
        The command-line arguments after the command's name.
    command_name
        The command's name, e.g. ``setup-project``.
    slurm_config_name
        File name of the default Slurm config to copy.

    Returns
    -------
    exit_code
        Zero once the configs are copied.
    """
    setup_parser = argparse.ArgumentParser(
        prog=f"spikesorted {command_name}",
        description=f"Copy {DEFAULT_PIPELINE_CONFIG_NAME} into the current folder.",
    )
    setup_parser.add_argument(
        "--slurm",
        action="store_true",
        help=f"Also copy {slurm_config_name} into the current folder.",
    )
    setup_parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Replace configs that already exist in the current folder.",
    )
    setup_options = setup_parser.parse_args(setup_arguments)

    return copy_default_configs(
        project_path=None,
        slurm_config_name=slurm_config_name if setup_options.slurm else None,
        overwrite=setup_options.overwrite,
    )


def copy_default_configs(
    project_path: str | pathlib.Path | None,
    slurm_config_name: str | None,
    overwrite: bool,
) -> int:
    """Copy the selected defaults for both CLI and Python project setup."""
    project_path = (
        pathlib.Path.cwd() if project_path is None else pathlib.Path(project_path)
    )
    default_config_paths = [DEFAULT_CONFIGS_PATH / DEFAULT_PIPELINE_CONFIG_NAME]
    if slurm_config_name is not None:
        default_config_paths.append(DEFAULT_CONFIGS_PATH / slurm_config_name)

    for default_config_path in default_config_paths:
        project_config_path = project_path / default_config_path.name

        if project_config_path.exists() and not overwrite:
            warnings.warn(
                f"{default_config_path.name} already exists in {project_path} "
                "and was not copied. Use --overwrite or overwrite=True to replace it.",
                stacklevel=2,
            )
            continue

        shutil.copyfile(default_config_path, project_config_path)
        print(f"Copied {default_config_path.name} to {project_path}")

    return 0
