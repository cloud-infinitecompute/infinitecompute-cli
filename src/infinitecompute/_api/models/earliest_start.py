from __future__ import annotations

import datetime
from collections.abc import Mapping
from typing import Any, TypeVar, cast

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

T = TypeVar("T", bound="EarliestStart")


@_attrs_define
class EarliestStart:
    """
    Attributes:
        message (str):
        when (str): now, queued, not_now or unknown
        at (datetime.datetime | None | Unset): Set for now, and for queued when it can be worked out: every job ahead
            runs to its limit and no server without an end is in the way. Never a guess
        jobs_ahead (int | None | Unset): Jobs that go first, when queued
    """

    message: str
    when: str
    at: datetime.datetime | None | Unset = UNSET
    jobs_ahead: int | None | Unset = UNSET
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)

    def to_dict(self) -> dict[str, Any]:
        message = self.message

        when = self.when

        at: None | str | Unset
        if isinstance(self.at, Unset):
            at = UNSET
        elif isinstance(self.at, datetime.datetime):
            at = self.at.isoformat()
        else:
            at = self.at

        jobs_ahead: int | None | Unset
        if isinstance(self.jobs_ahead, Unset):
            jobs_ahead = UNSET
        else:
            jobs_ahead = self.jobs_ahead

        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update(
            {
                "message": message,
                "when": when,
            }
        )
        if at is not UNSET:
            field_dict["at"] = at
        if jobs_ahead is not UNSET:
            field_dict["jobs_ahead"] = jobs_ahead

        return field_dict

    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        d = dict(src_dict)
        message = d.pop("message")

        when = d.pop("when")

        def _parse_at(data: object) -> datetime.datetime | None | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            try:
                if not isinstance(data, str):
                    raise TypeError()
                at_type_0 = datetime.datetime.fromisoformat(data)

                return at_type_0
            except (TypeError, ValueError, AttributeError, KeyError):
                pass
            return cast(datetime.datetime | None | Unset, data)

        at = _parse_at(d.pop("at", UNSET))

        def _parse_jobs_ahead(data: object) -> int | None | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            return cast(int | None | Unset, data)

        jobs_ahead = _parse_jobs_ahead(d.pop("jobs_ahead", UNSET))

        earliest_start = cls(
            message=message,
            when=when,
            at=at,
            jobs_ahead=jobs_ahead,
        )

        earliest_start.additional_properties = d
        return earliest_start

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
