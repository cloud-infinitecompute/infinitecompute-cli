from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, cast

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

T = TypeVar("T", bound="JobOutputs")


@_attrs_define
class JobOutputs:
    """
    Attributes:
        how_to (list[str]): How to get the files
        job_id (str):
        ready (bool): True when the job is over and the volume is free
        size_gb (int | None | Unset):
        status (None | str | Unset): The volume's status; null when deleted
        volume_id (None | str | Unset): null until the job has its volume
    """

    how_to: list[str]
    job_id: str
    ready: bool
    size_gb: int | None | Unset = UNSET
    status: None | str | Unset = UNSET
    volume_id: None | str | Unset = UNSET
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)

    def to_dict(self) -> dict[str, Any]:
        how_to = self.how_to

        job_id = self.job_id

        ready = self.ready

        size_gb: int | None | Unset
        if isinstance(self.size_gb, Unset):
            size_gb = UNSET
        else:
            size_gb = self.size_gb

        status: None | str | Unset
        if isinstance(self.status, Unset):
            status = UNSET
        else:
            status = self.status

        volume_id: None | str | Unset
        if isinstance(self.volume_id, Unset):
            volume_id = UNSET
        else:
            volume_id = self.volume_id

        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update(
            {
                "how_to": how_to,
                "job_id": job_id,
                "ready": ready,
            }
        )
        if size_gb is not UNSET:
            field_dict["size_gb"] = size_gb
        if status is not UNSET:
            field_dict["status"] = status
        if volume_id is not UNSET:
            field_dict["volume_id"] = volume_id

        return field_dict

    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        d = dict(src_dict)
        how_to = cast(list[str], d.pop("how_to"))

        job_id = d.pop("job_id")

        ready = d.pop("ready")

        def _parse_size_gb(data: object) -> int | None | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            return cast(int | None | Unset, data)

        size_gb = _parse_size_gb(d.pop("size_gb", UNSET))

        def _parse_status(data: object) -> None | str | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            return cast(None | str | Unset, data)

        status = _parse_status(d.pop("status", UNSET))

        def _parse_volume_id(data: object) -> None | str | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            return cast(None | str | Unset, data)

        volume_id = _parse_volume_id(d.pop("volume_id", UNSET))

        job_outputs = cls(
            how_to=how_to,
            job_id=job_id,
            ready=ready,
            size_gb=size_gb,
            status=status,
            volume_id=volume_id,
        )

        job_outputs.additional_properties = d
        return job_outputs

    @property
    def additional_keys(self) -> list[str]:
        return list(self.additional_properties.keys())

    def __getitem__(self, key: str) -> Any:
        return self.additional_properties[key]

    def __setitem__(self, key: str, value: Any) -> None:
        self.additional_properties[key] = value

    def __delitem__(self, key: str) -> None:
        del self.additional_properties[key]

    def __contains__(self, key: str) -> bool:
        return key in self.additional_properties
