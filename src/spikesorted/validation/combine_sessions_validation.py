"""Validate combine sessions configuration."""

from typing import Literal, NotRequired

from pydantic import ConfigDict, with_config
from typing_extensions import TypedDict


@with_config(ConfigDict(extra="forbid", strict=True))
class CombineSessionsConfig(TypedDict):
    """Concatenate sessions, optionally saving the combined recording."""

    method: Literal["concatenate"]
    save_preprocessed_copy: NotRequired[bool]
