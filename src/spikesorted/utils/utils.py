"""Shared pipeline utilities."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from spikesorted.validation.config_validation import Config

import sys
from pathlib import Path

import yaml


def load_pipeline_config(config_path: str | Path) -> Config:
    """Read the PIPELINE_CONFIG from disk."""
    from spikesorted.validation.config_validation import validate_config

    with Path(config_path).open(encoding="utf-8") as file:
        loaded_config = yaml.safe_load(file)

    return validate_config(loaded_config)


def message_user(message: str, verbose: bool) -> None:
    """Print a progress message to stderr when verbose output is enabled."""
    if verbose:
        print(message, file=sys.stderr, flush=True)
