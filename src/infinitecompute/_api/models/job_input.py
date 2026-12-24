from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar

from attrs import define as _attrs_define

T = TypeVar("T", bound="JobInput")


@_attrs_define
class JobInput:
    """
    Attributes:
        name (str): The volume is mounted read-only at /inputs/<name>
        volume_id (str): A volume of the project at the server type's site
    """

    name: str
    volume_id: str

    def to_dict(self) -> dict[str, Any]:
        name = self.name

        volume_id = self.volume_id

        field_dict: dict[str, Any] = {}

        field_dict.update(
            {
                "name": name,
                "volume_id": volume_id,
            }
        )

        return field_dict

    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        d = dict(src_dict)
        name = d.pop("name")

        volume_id = d.pop("volume_id")

        job_input = cls(
            name=name,
            volume_id=volume_id,
        )

        return job_input
