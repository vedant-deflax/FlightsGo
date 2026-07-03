"""
Pydantic schemas for the Booking domain.
"""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.models.booking import BookingStatus
from app.schemas.flight import FlightResponse


class BookingCreate(BaseModel):
    """Payload for POST /bookings - book seats on a flight."""

    flight_id: str
    seat_count: int = Field(
        default=1, gt=0, le=10, description="Number of seats to reserve (max 10 per booking)"
    )


class BookingResponse(BaseModel):
    """
    Public-facing representation of a booking.

    Includes the nested flight details so clients don't need a second
    request just to show what flight a booking is for.
    """

    id: str
    flight_id: str
    seat_count: int
    total_price: Decimal
    status: BookingStatus
    booked_at: datetime
    cancelled_at: datetime | None
    flight: FlightResponse

    model_config = ConfigDict(from_attributes=True)
