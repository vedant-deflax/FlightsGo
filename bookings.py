"""
Bookings router.

All endpoints require authentication - a user can only ever book,
cancel, or view their own bookings. There is no "view any user's
booking" endpoint here; that would belong in an admin-facing router if
needed later.

    POST   /api/v1/bookings/               - book seats on a flight
    POST   /api/v1/bookings/{id}/cancel     - cancel one of your bookings
    GET    /api/v1/bookings/me              - list your bookings

NOTE on cancellation route design: cancellation is exposed as
`POST /{id}/cancel` rather than `DELETE /{id}`. A booking is soft-cancelled
(its row and history are preserved, see `Booking.status`), not removed -
using DELETE would misleadingly imply the record itself is destroyed.
"""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.booking import BookingStatus
from app.models.user import User
from app.schemas.booking import BookingCreate, BookingResponse
from app.services import booking_service
from app.utils.dependencies import get_current_user

router = APIRouter(prefix="/bookings", tags=["Bookings"])


@router.post(
    "/",
    response_model=BookingResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Book seats on a flight",
)
def book_flight(
    booking_in: BookingCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> BookingResponse:
    """
    Reserve `seat_count` seats on the given flight for the current user.

    Fails with 409 if there aren't enough seats available, or 410 if the
    flight has already departed.
    """
    try:
        return booking_service.create_booking(db, current_user.id, booking_in)
    except booking_service.FlightNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except booking_service.FlightAlreadyDepartedError as exc:
        raise HTTPException(
            status_code=status.HTTP_410_GONE, detail=str(exc)
        ) from exc
    except booking_service.NotEnoughSeatsAvailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc


@router.post(
    "/{booking_id}/cancel",
    response_model=BookingResponse,
    summary="Cancel one of your bookings",
)
def cancel_booking(
    booking_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> BookingResponse:
    """
    Cancel a booking you own, releasing its seats back to the flight.

    Returns 404 if the booking doesn't exist *or* belongs to another
    user (these are treated identically to avoid revealing whether a
    given booking ID exists for someone else's account).
    """
    try:
        return booking_service.cancel_booking(db, current_user.id, booking_id)
    except booking_service.BookingNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except booking_service.BookingAlreadyCancelledError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc


@router.get(
    "/me",
    response_model=list[BookingResponse],
    summary="View my bookings",
)
def list_my_bookings(
    status_filter: BookingStatus | None = Query(
        default=None,
        alias="status",
        description="Optionally filter by 'confirmed' or 'cancelled'",
    ),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[BookingResponse]:
    """List the current user's bookings, most recently booked first."""
    return booking_service.list_my_bookings(
        db, current_user.id, status_filter=status_filter, skip=skip, limit=limit
    )
