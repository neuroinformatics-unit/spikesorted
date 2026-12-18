"""Shared pipeline utilities."""

from __future__ import annotations

import typing

if typing.TYPE_CHECKING:
    from spikesorted.validation import config_validation

import pathlib
import sys

import yaml


def load_pipeline_config(config_path: str | pathlib.Path) -> config_validation.Config:
    """Read the PIPELINE_CONFIG from disk."""
    from spikesorted.validation import config_validation

    with pathlib.Path(config_path).open(encoding="utf-8") as file:
        loaded_config = yaml.safe_load(file)

    return config_validation.validate_config(loaded_config)


def message_user(message: str, verbose: bool) -> None:
    """Print a progress message to stderr when verbose output is enabled."""
    if verbose:
        print(message, file=sys.stderr, flush=True)
