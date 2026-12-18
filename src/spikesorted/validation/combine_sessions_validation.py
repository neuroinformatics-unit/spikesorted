"""Validate combine sessions configuration."""

import typing

import pydantic
import typing_extensions


@pydantic.with_config(pydantic.ConfigDict(extra="forbid", strict=True))
class CombineSessionsConfig(typing_extensions.TypedDict):
    """Concatenate sessions, optionally saving the combined recording."""

    method: typing.Literal["concatenate"]
    save_preprocessed_copy: typing.NotRequired[bool]
