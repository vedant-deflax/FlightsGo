"""
Booking service layer.

Contains the business logic for reserving and cancelling flight seats.

Concurrency / overbooking safety
---------------------------------
Booking a seat requires a read-then-write on `Flight.available_seats`
(check it's > 0, then decrement it). If two requests for the last seat
on a flight run concurrently, a naive read-then-write is a classic race
condition: both requests could read `available_seats == 1`, both decide
there's room, and both commit a booking - overselling the flight.

This is prevented two ways, layered for defense-in-depth:

1. **Pessimistic row locking**: `create_booking` and `cancel_booking`
   fetch the `Flight` row with `.with_for_update()`, which issues a
   `SELECT ... FOR UPDATE` on PostgreSQL. This locks the row for the
   duration of the transaction, so a second concurrent request for the
   same flight blocks until the first transaction commits or rolls
   back - it then re-reads the now-updated `available_seats` and makes
   its decision on fresh data. (On SQLite, used here only for local
   dev/testing, `FOR UPDATE` is a no-op since SQLite has no row-level
   locking - correctness in production depends on PostgreSQL.)

2. **Database CHECK constraint**: `Flight.available_seats >= 0` is
   enforced at the database level (see `models/flight.py`). Even if the
   locking above were somehow bypassed, the database itself refuses to
   let seats go negative, and we translate that failure into a clean
   `NotEnoughSeatsAvailableError` instead of a raw 500.

3. **Single atomic transaction**: the flight's seat decrement and the
   new booking row are written in the same transaction (one `db.commit()`).
   Either both persist or neither does - a crash mid-operation can't
   leave seats decremented with no corresponding booking, or vice versa.
"""

from datetime import datetime, timezone

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.booking import Booking, BookingStatus
from app.models.flight import Flight
from app.schemas.booking import BookingCreate


class BookingServiceError(Exception):
    """Base exception for booking-related failures raised by this layer."""


class FlightNotFoundError(BookingServiceError):
    """Raised when the flight being booked does not exist."""


class BookingNotFoundError(BookingServiceError):
    """Raised when a booking lookup fails or the booking doesn't belong
    to the requesting user (the two cases are deliberately indistinguishable
    to callers, to avoid leaking the existence of other users' bookings)."""


class NotEnoughSeatsAvailableError(BookingServiceError):
    """Raised when a booking would exceed the flight's available seats."""


class FlightAlreadyDepartedError(BookingServiceError):
    """Raised when attempting to book a flight whose departure time has
    already passed. (Cancellation is intentionally still allowed after
    departure - e.g. to process a no-show/refund - so this does not apply
    to `cancel_booking`.)"""


class BookingAlreadyCancelledError(BookingServiceError):
    """Raised when attempting to cancel a booking that's already cancelled."""


def _is_in_the_past(moment: datetime) -> bool:
    """
    Compare a stored datetime against "now", tolerating naive datetimes.

    PostgreSQL's `TIMESTAMPTZ` always round-trips timezone-aware
    datetimes, but SQLite (used here for local dev/tests) has no native
    timezone type and can hand back naive datetimes. Since every
    datetime this app writes is UTC, a naive value read back is treated
    as UTC rather than raising a `TypeError` on comparison.
    """
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment <= datetime.now(timezone.utc)


def create_booking(db: Session, user_id: str, booking_in: BookingCreate) -> Booking:
    """
    Reserve seats on a flight for a user, atomically.

    Raises:
        FlightNotFoundError: if the flight doesn't exist.
        FlightAlreadyDepartedError: if the flight's departure time has
            already passed.
        NotEnoughSeatsAvailableError: if there aren't enough seats left.
    """
    # SELECT ... FOR UPDATE: locks this flight row until we commit/rollback,
    # so concurrent bookings on the same flight are serialized rather than
    # racing on a stale read of available_seats. See module docstring.
    flight = (
        db.query(Flight)
        .filter(Flight.id == booking_in.flight_id)
        .with_for_update()
        .first()
    )

    if flight is None:
        raise FlightNotFoundError(
            f"No flight found with id '{booking_in.flight_id}'."
        )

    if _is_in_the_past(flight.departure_time):
        raise FlightAlreadyDepartedError(
            f"Flight '{flight.flight_number}' has already departed and "
            "can no longer be booked."
        )

    if flight.available_seats < booking_in.seat_count:
        raise NotEnoughSeatsAvailableError(
            f"Only {flight.available_seats} seat(s) available on flight "
            f"'{flight.flight_number}', but {booking_in.seat_count} were requested."
        )

    # --- Begin atomic unit of work: seat decrement + booking creation ---
    flight.available_seats -= booking_in.seat_count

    new_booking = Booking(
        user_id=user_id,
        flight_id=flight.id,
        seat_count=booking_in.seat_count,
        total_price=flight.price * booking_in.seat_count,
        status=BookingStatus.CONFIRMED,
    )
    db.add(new_booking)

    try:
        db.commit()
    except IntegrityError:
        # Belt-and-suspenders: the DB-level CHECK constraint on
        # available_seats caught a race the row lock should have already
        # prevented. Roll back cleanly and report it as a normal booking
        # failure rather than a 500.
        db.rollback()
        raise NotEnoughSeatsAvailableError(
            "Booking failed due to a seat availability conflict; please try again."
        ) from None
    # --- End atomic unit of work ---

    db.refresh(new_booking)
    return new_booking


def cancel_booking(db: Session, user_id: str, booking_id: str) -> Booking:
    """
    Cancel a user's booking and release its seats back to the flight.

    Raises:
        BookingNotFoundError: if no such booking exists, or it belongs
            to a different user.
        BookingAlreadyCancelledError: if the booking was already cancelled.
    """
    booking = (
        db.query(Booking)
        .filter(Booking.id == booking_id)
        .with_for_update()
        .first()
    )

    if booking is None or booking.user_id != user_id:
        raise BookingNotFoundError(f"No booking found with id '{booking_id}'.")

    if booking.status == BookingStatus.CANCELLED:
        raise BookingAlreadyCancelledError(
            f"Booking '{booking_id}' has already been cancelled."
        )

    # Lock the flight row too, since we're about to modify its seat count -
    # same reasoning as in create_booking.
    flight = (
        db.query(Flight).filter(Flight.id == booking.flight_id).with_for_update().first()
    )

    # --- Begin atomic unit of work: release seats + mark cancelled ---
    if flight is not None:
        flight.available_seats += booking.seat_count

    booking.status = BookingStatus.CANCELLED
    booking.cancelled_at = datetime.now(timezone.utc)

    db.commit()
    # --- End atomic unit of work ---

    db.refresh(booking)
    return booking


def list_my_bookings(
    db: Session,
    user_id: str,
    status_filter: BookingStatus | None = None,
    skip: int = 0,
    limit: int = 100,
) -> list[Booking]:
    """
    Return a page of the given user's bookings, most recent first.

    `status_filter` optionally restricts results to CONFIRMED or
    CANCELLED bookings; omitted, both are returned.
    """
    query = db.query(Booking).filter(Booking.user_id == user_id)

    if status_filter is not None:
        query = query.filter(Booking.status == status_filter)

    return (
        query.order_by(Booking.booked_at.desc()).offset(skip).limit(limit).all()
    )
