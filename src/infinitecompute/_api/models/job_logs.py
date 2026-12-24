from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar

from attrs import define as _attrs_define
from attrs import field as _attrs_field

T = TypeVar("T", bound="JobLogs")


@_attrs_define
class JobLogs:
    """
    Attributes:
        full_log (str): Where the complete log is on the outputs volume
        job_id (str):
        text (str): The end of the container's output, printable text only
        truncated (bool): True when lines are missing from `text`
    """

    full_log: str
    job_id: str
    text: str
    truncated: bool
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)

    def to_dict(self) -> dict[str, Any]:
        full_log = self.full_log

        job_id = self.job_id

        text = self.text

        truncated = self.truncated

        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update(
            {
                "full_log": full_log,
                "job_id": job_id,
                "text": text,
                "truncated": truncated,
            }
        )

        return field_dict

    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        d = dict(src_dict)
        full_log = d.pop("full_log")

        job_id = d.pop("job_id")

        text = d.pop("text")

        truncated = d.pop("truncated")

        job_logs = cls(
            full_log=full_log,
            job_id=job_id,
            text=text,
            truncated=truncated,
        )

        job_logs.additional_properties = d
        return job_logs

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
