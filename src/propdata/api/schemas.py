"""Response DTOs: the API contract (OpenAPI is generated from these and checked in CI)."""

import datetime as dt
from typing import Literal

from pydantic import BaseModel, Field, HttpUrl

PropertyType = Literal["detached", "semi_detached", "terraced", "flat", "other"]
EventType = Literal["sale.created", "sale.updated", "sale.deleted", "batch.completed"]


class Sale(BaseModel):
    transaction_id: str
    price: int = Field(description="GBP")
    transfer_date: dt.date
    postcode: str | None
    outward_code: str | None
    property_type: PropertyType
    new_build: bool
    tenure: Literal["freehold", "leasehold", "unknown"]
    address: str
    town: str | None
    district: str | None
    county: str | None
    standard_price_paid: bool = Field(description="false for category B (repossessions, buy-to-let, non-private buyers)")


class SalesPage(BaseModel):
    data: list[Sale]
    next_cursor: str | None
    attribution: str


class DistrictMonth(BaseModel):
    month: dt.date
    sales: int
    median_price: int
    mean_price: int
    detached: int
    semi_detached: int
    terraced: int
    flat: int


class DistrictStats(BaseModel):
    district: str
    months: list[DistrictMonth]
    attribution: str


class HpiPoint(BaseModel):
    month: dt.date
    average_price: float | None
    hpi_index: float | None
    change_12m_pct: float | None
    sales_volume: int | None


class HpiSeries(BaseModel):
    area_code: str
    region_name: str
    points: list[HpiPoint]
    attribution: str


class Feed(BaseModel):
    day: str
    name: str
    bytes: int
    url: str = Field(description="presigned, valid for 1 hour")


class WebhookIn(BaseModel):
    url: HttpUrl
    events: list[EventType] = Field(min_length=1)
    district: str | None = Field(default=None, description="only sale.* events for this local authority district")


class Webhook(BaseModel):
    id: str
    url: str
    events: list[str]
    district: str | None
    active: bool
    created_at: dt.datetime


class WebhookCreated(Webhook):
    secret: str = Field(description="shown once; verify webhook-signature with it (Standard Webhooks)")


class Delivery(BaseModel):
    id: int
    event_id: str
    event_type: str
    status: Literal["pending", "delivered", "dead"]
    attempts: int
    last_status: int | None
    last_error: str | None
    created_at: dt.datetime
    delivered_at: dt.datetime | None


class Usage(BaseModel):
    key_prefix: str
    name: str
    plan: Literal["free", "pro", "enterprise"]
    per_minute_limit: int
    today_used: int
    today_limit: int
    data_version: int


class KeyCreated(BaseModel):
    key: str = Field(description="shown once")
    prefix: str
    plan: Literal["free", "pro", "enterprise"]


class KeyIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    plan: Literal["free", "pro", "enterprise"] = "free"


class Problem(BaseModel):
    """RFC 9457 problem details."""
    type: str = "about:blank"
    title: str
    status: int
    detail: str | None = None
