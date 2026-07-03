"""
Pydantic schemas for the Flight domain.

Mirrors the pattern used for User schemas: `*Base` holds shared fields,
`*Create` is the admin-facing creation payload, `*Update` allows partial
edits, and `*Response` defines the public read shape.
"""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class FlightBase(BaseModel):
    """Fields common to creating and reading a flight."""

    flight_number: str = Field(
        min_length=2, max_length=20, description="Airline-issued flight code, e.g. 'AI202'"
    )
    airline: str = Field(min_length=1, max_length=100)
    source: str = Field(min_length=1, max_length=100, description="Origin city/airport")
    destination: str = Field(
        min_length=1, max_length=100, description="Destination city/airport"
    )
    departure_time: datetime
    arrival_time: datetime
    price: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    total_seats: int = Field(gt=0, le=1000)

    @model_validator(mode="after")
    def validate_schedule(self) -> "FlightBase":
        """Cross-field validation that can't be expressed with a single Field."""
        if self.arrival_time <= self.departure_time:
            raise ValueError("arrival_time must be after departure_time")

        if self.source.strip().lower() == self.destination.strip().lower():
            raise ValueError("source and destination must be different")

        return self


class FlightCreate(FlightBase):
    """Payload for POST /flights (admin only). `available_seats` is derived
    from `total_seats` server-side, not accepted from the client."""

    pass


class FlightUpdate(BaseModel):
    """
    Payload for PUT /flights/{id} (admin only).

    All fields are optional so admins can update just the fields that
    changed (e.g. only the price) without resending the entire record.
    Fields explicitly omitted by the client are left untouched - see
    `flight_service.update_flight` for how this is applied.
    """

    flight_number: str | None = Field(default=None, min_length=2, max_length=20)
    airline: str | None = Field(default=None, min_length=1, max_length=100)
    source: str | None = Field(default=None, min_length=1, max_length=100)
    destination: str | None = Field(default=None, min_length=1, max_length=100)
    departure_time: datetime | None = None
    arrival_time: datetime | None = None
    price: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    # Updating total_seats is allowed (e.g. aircraft swap); the service
    # layer reconciles `available_seats` accordingly rather than accepting
    # it directly here, which would let an admin fabricate inventory.
    total_seats: int | None = Field(default=None, gt=0, le=1000)

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="after")
    def validate_schedule(self) -> "FlightUpdate":
        """Only validate ordering when both times are actually being updated
        together; partial-time updates are checked against existing data
        in the service layer instead."""
        if (
            self.departure_time is not None
            and self.arrival_time is not None
            and self.arrival_time <= self.departure_time
        ):
            raise ValueError("arrival_time must be after departure_time")

        if (
            self.source is not None
            and self.destination is not None
            and self.source.strip().lower() == self.destination.strip().lower()
        ):
            raise ValueError("source and destination must be different")

        return self


class FlightResponse(FlightBase):
    """Public-facing representation of a flight, returned by all endpoints."""

    id: str
    available_seats: int
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
