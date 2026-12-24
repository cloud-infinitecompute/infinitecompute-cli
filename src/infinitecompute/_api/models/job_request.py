from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, TypeVar, cast

from attrs import define as _attrs_define

from ..types import UNSET, Unset

if TYPE_CHECKING:
    from ..models.job_input import JobInput
    from ..models.job_request_env import JobRequestEnv


T = TypeVar("T", bound="JobRequest")


@_attrs_define
class JobRequest:
    """
    Attributes:
        container_image (str): A container image anyone can pull, e.g. ghcr.io/lab/train:v1
        name (str):
        server_type (str): A GPU server type's name or id (see /server-types)
        time_limit_seconds (int): The longest the job's server may exist, starting it included. The container is stopped
            240 seconds before the end to save its outputs
        budget (None | str | Unset): The most the job may cost, as a decimal string in your currency, e.g. 25.00. It
            shortens the time limit when needed
        command (list[str] | Unset): Arguments for the container, as a list. No shell reads them. Empty: the image's own
            command
        disk_gb (int | Unset): System disk, which holds the container image. It goes with the server Default: 100.
        env (JobRequestEnv | Unset): Environment variables. Never secrets: they are kept readable, and values that look
            like secrets are refused. Put a secret in a file on a volume in `inputs`
        inputs (list[JobInput] | Unset):
        outputs_gb (int | Unset): Size of the new volume mounted at /outputs. It stays after the job Default: 50.
        outputs_volume_id (None | str | Unset): Use this volume of the project for /outputs instead of a new one
        script (None | str | Unset): A file for the container at /job/script, at most 16384 bytes. Run it from
            `command`, e.g. ["python", "/job/script"]
        ssh_key (None | str | Unset): One of your SSH keys, to log in while the job runs
    """

    container_image: str
    name: str
    server_type: str
    time_limit_seconds: int
    budget: None | str | Unset = UNSET
    command: list[str] | Unset = UNSET
    disk_gb: int | Unset = 100
    env: JobRequestEnv | Unset = UNSET
    inputs: list[JobInput] | Unset = UNSET
    outputs_gb: int | Unset = 50
    outputs_volume_id: None | str | Unset = UNSET
    script: None | str | Unset = UNSET
    ssh_key: None | str | Unset = UNSET

    def to_dict(self) -> dict[str, Any]:
        container_image = self.container_image

        name = self.name

        server_type = self.server_type

        time_limit_seconds = self.time_limit_seconds

        budget: None | str | Unset
        if isinstance(self.budget, Unset):
            budget = UNSET
        else:
            budget = self.budget

        command: list[str] | Unset = UNSET
        if not isinstance(self.command, Unset):
            command = self.command

        disk_gb = self.disk_gb

        env: dict[str, Any] | Unset = UNSET
        if not isinstance(self.env, Unset):
            env = self.env.to_dict()

        inputs: list[dict[str, Any]] | Unset = UNSET
        if not isinstance(self.inputs, Unset):
            inputs = []
            for inputs_item_data in self.inputs:
                inputs_item = inputs_item_data.to_dict()
                inputs.append(inputs_item)

        outputs_gb = self.outputs_gb

        outputs_volume_id: None | str | Unset
        if isinstance(self.outputs_volume_id, Unset):
            outputs_volume_id = UNSET
        else:
            outputs_volume_id = self.outputs_volume_id

        script: None | str | Unset
        if isinstance(self.script, Unset):
            script = UNSET
        else:
            script = self.script

        ssh_key: None | str | Unset
        if isinstance(self.ssh_key, Unset):
            ssh_key = UNSET
        else:
            ssh_key = self.ssh_key

        field_dict: dict[str, Any] = {}

        field_dict.update(
            {
                "container_image": container_image,
                "name": name,
                "server_type": server_type,
                "time_limit_seconds": time_limit_seconds,
            }
        )
        if budget is not UNSET:
            field_dict["budget"] = budget
        if command is not UNSET:
            field_dict["command"] = command
        if disk_gb is not UNSET:
            field_dict["disk_gb"] = disk_gb
        if env is not UNSET:
            field_dict["env"] = env
        if inputs is not UNSET:
            field_dict["inputs"] = inputs
        if outputs_gb is not UNSET:
            field_dict["outputs_gb"] = outputs_gb
        if outputs_volume_id is not UNSET:
            field_dict["outputs_volume_id"] = outputs_volume_id
        if script is not UNSET:
            field_dict["script"] = script
        if ssh_key is not UNSET:
            field_dict["ssh_key"] = ssh_key

        return field_dict

    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        from ..models.job_input import JobInput  # noqa: PLC0415
        from ..models.job_request_env import JobRequestEnv  # noqa: PLC0415

        d = dict(src_dict)
        container_image = d.pop("container_image")

        name = d.pop("name")

        server_type = d.pop("server_type")

        time_limit_seconds = d.pop("time_limit_seconds")

        def _parse_budget(data: object) -> None | str | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            return cast(None | str | Unset, data)

        budget = _parse_budget(d.pop("budget", UNSET))

        command = cast(list[str], d.pop("command", UNSET))

        disk_gb = d.pop("disk_gb", UNSET)

        _env = d.pop("env", UNSET)
        env: JobRequestEnv | Unset
        if isinstance(_env, Unset):
            env = UNSET
        else:
            env = JobRequestEnv.from_dict(_env)

        _inputs = d.pop("inputs", UNSET)
        inputs: list[JobInput] | Unset = UNSET
        if _inputs is not UNSET:
            inputs = []
            for inputs_item_data in _inputs:
                inputs_item = JobInput.from_dict(inputs_item_data)

                inputs.append(inputs_item)

        outputs_gb = d.pop("outputs_gb", UNSET)

        def _parse_outputs_volume_id(data: object) -> None | str | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            return cast(None | str | Unset, data)

        outputs_volume_id = _parse_outputs_volume_id(d.pop("outputs_volume_id", UNSET))

        def _parse_script(data: object) -> None | str | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            return cast(None | str | Unset, data)

        script = _parse_script(d.pop("script", UNSET))

        def _parse_ssh_key(data: object) -> None | str | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            return cast(None | str | Unset, data)

        ssh_key = _parse_ssh_key(d.pop("ssh_key", UNSET))

        job_request = cls(
            container_image=container_image,
            name=name,
            server_type=server_type,
            time_limit_seconds=time_limit_seconds,
            budget=budget,
            command=command,
            disk_gb=disk_gb,
            env=env,
            inputs=inputs,
            outputs_gb=outputs_gb,
            outputs_volume_id=outputs_volume_id,
            script=script,
            ssh_key=ssh_key,
        )

        return job_request
