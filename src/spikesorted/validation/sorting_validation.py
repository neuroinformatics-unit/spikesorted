"""Validate sorting configuration."""

import typing

import pydantic
import typing_extensions


@pydantic.with_config(pydantic.ConfigDict(extra="forbid", strict=True))
class SortingConfig(typing_extensions.TypedDict):
    """Choose the sorter and, optionally, its parameters."""

    sorter: str
    params: typing.NotRequired[dict[str, typing.Any]]
