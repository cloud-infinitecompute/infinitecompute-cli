from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, TypeVar

from attrs import define as _attrs_define
from attrs import field as _attrs_field

if TYPE_CHECKING:
    from ..models.earliest_start import EarliestStart
    from ..models.site import Site


T = TypeVar("T", bound="JobQuote")


@_attrs_define
class JobQuote:
    """
    Attributes:
        currency (str):
        earliest_start (EarliestStart):
        gpu_model (str):
        gpus (int):
        hourly_price (str): Decimal string, for the whole server
        limited_by_budget (bool):
        max_cost (str): Decimal string: the time limit at that price
        server_type (str):
        site (Site):
        time_limit_seconds (int): After the budget, if you gave one
    """

    currency: str
    earliest_start: EarliestStart
    gpu_model: str
    gpus: int
    hourly_price: str
    limited_by_budget: bool
    max_cost: str
    server_type: str
    site: Site
    time_limit_seconds: int
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)

    def to_dict(self) -> dict[str, Any]:
        currency = self.currency

        earliest_start = self.earliest_start.to_dict()

        gpu_model = self.gpu_model

        gpus = self.gpus

        hourly_price = self.hourly_price

        limited_by_budget = self.limited_by_budget

        max_cost = self.max_cost

        server_type = self.server_type

        site = self.site.to_dict()

        time_limit_seconds = self.time_limit_seconds

        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update(
            {
                "currency": currency,
                "earliest_start": earliest_start,
                "gpu_model": gpu_model,
                "gpus": gpus,
                "hourly_price": hourly_price,
                "limited_by_budget": limited_by_budget,
                "max_cost": max_cost,
                "server_type": server_type,
                "site": site,
                "time_limit_seconds": time_limit_seconds,
            }
        )

        return field_dict

    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        from ..models.earliest_start import EarliestStart  # noqa: PLC0415
        from ..models.site import Site  # noqa: PLC0415

        d = dict(src_dict)
        currency = d.pop("currency")

        earliest_start = EarliestStart.from_dict(d.pop("earliest_start"))

        gpu_model = d.pop("gpu_model")

        gpus = d.pop("gpus")

        hourly_price = d.pop("hourly_price")

        limited_by_budget = d.pop("limited_by_budget")

        max_cost = d.pop("max_cost")

        server_type = d.pop("server_type")

        site = Site.from_dict(d.pop("site"))

        time_limit_seconds = d.pop("time_limit_seconds")

        job_quote = cls(
            currency=currency,
            earliest_start=earliest_start,
            gpu_model=gpu_model,
            gpus=gpus,
            hourly_price=hourly_price,
            limited_by_budget=limited_by_budget,
            max_cost=max_cost,
            server_type=server_type,
            site=site,
            time_limit_seconds=time_limit_seconds,
        )

        job_quote.additional_properties = d
        return job_quote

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
