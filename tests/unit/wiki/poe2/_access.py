"""Typed access helpers for test doubles and private module members."""

from typing import cast


def get_attribute(obj: object, name: str) -> object:
    return cast("object", getattr(obj, name))


def set_attribute(obj: object, name: str, value: object) -> None:
    setattr(obj, name, value)
