from __future__ import annotations

import datetime
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, TypeVar, cast

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

if TYPE_CHECKING:
    from ..models.site import Site


T = TypeVar("T", bound="Job")


@_attrs_define
class Job:
    """
    Attributes:
        command (list[str]):
        container_image (str):
        created_at (datetime.datetime):
        currency (str):
        env_names (list[str]): Names only; values are not returned
        gpu_model (str):
        gpus (int):
        hourly_price (str):
        id (str):
        max_cost (str):
        name (str):
        server_type (str):
        site (Site):
        state (str): queued, starting, running, stopping, succeeded, failed, cancelled, timed_out, result_unknown
        time_limit_seconds (int):
        deadline (datetime.datetime | None | Unset): Its server is gone by then
        ended_at (datetime.datetime | None | Unset):
        exit_code (int | None | Unset): The container's exit code
        jobs_ahead (int | None | Unset): For one queued job: how many go first
        outputs_volume_id (None | str | Unset):
        reason (None | str | Unset): For people: why it ended or is ending, or why its last start was put off
        server_id (None | str | Unset): While the job has a server
        started_at (datetime.datetime | None | Unset):
        step (None | str | Unset): While it runs: preparing, pulling, running or saving
    """

    command: list[str]
    container_image: str
    created_at: datetime.datetime
    currency: str
    env_names: list[str]
    gpu_model: str
    gpus: int
    hourly_price: str
    id: str
    max_cost: str
    name: str
    server_type: str
    site: Site
    state: str
    time_limit_seconds: int
    deadline: datetime.datetime | None | Unset = UNSET
    ended_at: datetime.datetime | None | Unset = UNSET
    exit_code: int | None | Unset = UNSET
    jobs_ahead: int | None | Unset = UNSET
    outputs_volume_id: None | str | Unset = UNSET
    reason: None | str | Unset = UNSET
    server_id: None | str | Unset = UNSET
    started_at: datetime.datetime | None | Unset = UNSET
    step: None | str | Unset = UNSET
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)

    def to_dict(self) -> dict[str, Any]:
        command = self.command

        container_image = self.container_image

        created_at = self.created_at.isoformat()

        currency = self.currency

        env_names = self.env_names

        gpu_model = self.gpu_model

        gpus = self.gpus

        hourly_price = self.hourly_price

        id = self.id

        max_cost = self.max_cost

        name = self.name

        server_type = self.server_type

        site = self.site.to_dict()

        state = self.state

        time_limit_seconds = self.time_limit_seconds

        deadline: None | str | Unset
        if isinstance(self.deadline, Unset):
            deadline = UNSET
        elif isinstance(self.deadline, datetime.datetime):
            deadline = self.deadline.isoformat()
        else:
            deadline = self.deadline

        ended_at: None | str | Unset
        if isinstance(self.ended_at, Unset):
            ended_at = UNSET
        elif isinstance(self.ended_at, datetime.datetime):
            ended_at = self.ended_at.isoformat()
        else:
            ended_at = self.ended_at

        exit_code: int | None | Unset
        if isinstance(self.exit_code, Unset):
            exit_code = UNSET
        else:
            exit_code = self.exit_code

        jobs_ahead: int | None | Unset
        if isinstance(self.jobs_ahead, Unset):
            jobs_ahead = UNSET
        else:
            jobs_ahead = self.jobs_ahead

        outputs_volume_id: None | str | Unset
        if isinstance(self.outputs_volume_id, Unset):
            outputs_volume_id = UNSET
        else:
            outputs_volume_id = self.outputs_volume_id

        reason: None | str | Unset
        if isinstance(self.reason, Unset):
            reason = UNSET
        else:
            reason = self.reason

        server_id: None | str | Unset
        if isinstance(self.server_id, Unset):
            server_id = UNSET
        else:
            server_id = self.server_id

        started_at: None | str | Unset
        if isinstance(self.started_at, Unset):
            started_at = UNSET
        elif isinstance(self.started_at, datetime.datetime):
            started_at = self.started_at.isoformat()
        else:
            started_at = self.started_at

        step: None | str | Unset
        if isinstance(self.step, Unset):
            step = UNSET
        else:
            step = self.step

        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update(
            {
                "command": command,
                "container_image": container_image,
                "created_at": created_at,
                "currency": currency,
                "env_names": env_names,
                "gpu_model": gpu_model,
                "gpus": gpus,
                "hourly_price": hourly_price,
                "id": id,
                "max_cost": max_cost,
                "name": name,
                "server_type": server_type,
                "site": site,
                "state": state,
                "time_limit_seconds": time_limit_seconds,
            }
        )
        if deadline is not UNSET:
            field_dict["deadline"] = deadline
        if ended_at is not UNSET:
            field_dict["ended_at"] = ended_at
        if exit_code is not UNSET:
            field_dict["exit_code"] = exit_code
        if jobs_ahead is not UNSET:
            field_dict["jobs_ahead"] = jobs_ahead
        if outputs_volume_id is not UNSET:
            field_dict["outputs_volume_id"] = outputs_volume_id
        if reason is not UNSET:
            field_dict["reason"] = reason
        if server_id is not UNSET:
            field_dict["server_id"] = server_id
        if started_at is not UNSET:
            field_dict["started_at"] = started_at
        if step is not UNSET:
            field_dict["step"] = step

        return field_dict

    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        from ..models.site import Site  # noqa: PLC0415

        d = dict(src_dict)
        command = cast(list[str], d.pop("command"))

        container_image = d.pop("container_image")

        created_at = datetime.datetime.fromisoformat(d.pop("created_at"))

        currency = d.pop("currency")

        env_names = cast(list[str], d.pop("env_names"))

        gpu_model = d.pop("gpu_model")

        gpus = d.pop("gpus")

        hourly_price = d.pop("hourly_price")

        id = d.pop("id")

        max_cost = d.pop("max_cost")

        name = d.pop("name")

        server_type = d.pop("server_type")

        site = Site.from_dict(d.pop("site"))

        state = d.pop("state")

        time_limit_seconds = d.pop("time_limit_seconds")

        def _parse_deadline(data: object) -> datetime.datetime | None | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            try:
                if not isinstance(data, str):
                    raise TypeError()
                deadline_type_0 = datetime.datetime.fromisoformat(data)

                return deadline_type_0
            except (TypeError, ValueError, AttributeError, KeyError):
                pass
            return cast(datetime.datetime | None | Unset, data)

        deadline = _parse_deadline(d.pop("deadline", UNSET))

        def _parse_ended_at(data: object) -> datetime.datetime | None | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            try:
                if not isinstance(data, str):
                    raise TypeError()
                ended_at_type_0 = datetime.datetime.fromisoformat(data)

                return ended_at_type_0
            except (TypeError, ValueError, AttributeError, KeyError):
                pass
            return cast(datetime.datetime | None | Unset, data)

        ended_at = _parse_ended_at(d.pop("ended_at", UNSET))

        def _parse_exit_code(data: object) -> int | None | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            return cast(int | None | Unset, data)

        exit_code = _parse_exit_code(d.pop("exit_code", UNSET))

        def _parse_jobs_ahead(data: object) -> int | None | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            return cast(int | None | Unset, data)

        jobs_ahead = _parse_jobs_ahead(d.pop("jobs_ahead", UNSET))

        def _parse_outputs_volume_id(data: object) -> None | str | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            return cast(None | str | Unset, data)

        outputs_volume_id = _parse_outputs_volume_id(d.pop("outputs_volume_id", UNSET))

        def _parse_reason(data: object) -> None | str | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            return cast(None | str | Unset, data)

        reason = _parse_reason(d.pop("reason", UNSET))

        def _parse_server_id(data: object) -> None | str | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            return cast(None | str | Unset, data)

        server_id = _parse_server_id(d.pop("server_id", UNSET))

        def _parse_started_at(data: object) -> datetime.datetime | None | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            try:
                if not isinstance(data, str):
                    raise TypeError()
                started_at_type_0 = datetime.datetime.fromisoformat(data)

                return started_at_type_0
            except (TypeError, ValueError, AttributeError, KeyError):
                pass
            return cast(datetime.datetime | None | Unset, data)

        started_at = _parse_started_at(d.pop("started_at", UNSET))

        def _parse_step(data: object) -> None | str | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            return cast(None | str | Unset, data)

        step = _parse_step(d.pop("step", UNSET))

        job = cls(
            command=command,
            container_image=container_image,
            created_at=created_at,
            currency=currency,
            env_names=env_names,
            gpu_model=gpu_model,
            gpus=gpus,
            hourly_price=hourly_price,
            id=id,
            max_cost=max_cost,
            name=name,
            server_type=server_type,
            site=site,
            state=state,
            time_limit_seconds=time_limit_seconds,
            deadline=deadline,
            ended_at=ended_at,
            exit_code=exit_code,
            jobs_ahead=jobs_ahead,
            outputs_volume_id=outputs_volume_id,
            reason=reason,
            server_id=server_id,
            started_at=started_at,
            step=step,
        )

        job.additional_properties = d
        return job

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
