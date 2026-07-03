"""
Flight service layer.

Contains business logic for managing flight inventory: creation,
updates, deletion, listing, and search. As with `auth_service`, routers
stay thin and delegate here, and this layer raises domain-specific
exceptions rather than HTTP exceptions so it stays framework-agnostic
and easy to unit test in isolation.
"""

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.flight import Flight
from app.schemas.flight import FlightCreate, FlightUpdate


class FlightServiceError(Exception):
    """Base exception for flight-related failures raised by this layer."""


class FlightNotFoundError(FlightServiceError):
    """Raised when a flight lookup by ID finds no matching record."""


class DuplicateFlightNumberError(FlightServiceError):
    """Raised when creating/updating a flight would violate the unique
    constraint on `flight_number`."""


class InvalidSeatUpdateError(FlightServiceError):
    """Raised when a `total_seats` update would drop capacity below the
    number of seats already booked."""


class FlightHasBookingsError(FlightServiceError):
    """Raised when attempting to delete a flight that still has bookings
    referencing it (active or cancelled) - deleting it would either be
    blocked by the database's foreign key constraint or silently orphan
    booking history, so we surface this as an explicit domain error."""


def create_flight(db: Session, flight_in: FlightCreate) -> Flight:
    """
    Create a new flight record.

    `available_seats` is initialized to `total_seats` - a brand-new
    flight starts with a full inventory of unbooked seats.

    Raises:
        DuplicateFlightNumberError: if `flight_number` is already in use.
    """
    new_flight = Flight(
        flight_number=flight_in.flight_number,
        airline=flight_in.airline,
        source=flight_in.source,
        destination=flight_in.destination,
        departure_time=flight_in.departure_time,
        arrival_time=flight_in.arrival_time,
        price=flight_in.price,
        total_seats=flight_in.total_seats,
        available_seats=flight_in.total_seats,
    )

    db.add(new_flight)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise DuplicateFlightNumberError(
            f"A flight with number '{flight_in.flight_number}' already exists."
        ) from None

    db.refresh(new_flight)
    return new_flight


def get_flight(db: Session, flight_id: str) -> Flight:
    """
    Fetch a single flight by ID.

    Raises:
        FlightNotFoundError: if no flight with that ID exists.
    """
    flight = db.get(Flight, flight_id)
    if flight is None:
        raise FlightNotFoundError(f"No flight found with id '{flight_id}'.")
    return flight


def list_flights(db: Session, skip: int = 0, limit: int = 100) -> list[Flight]:
    """
    Return a page of all flights, ordered by soonest departure first.

    `skip`/`limit` provide simple offset-based pagination suitable for
    an admin/browse view. For very large datasets, keyset pagination
    would scale better, but offset pagination is simpler and sufficient
    at this stage.
    """
    return (
        db.query(Flight)
        .order_by(Flight.departure_time.asc())
        .offset(skip)
        .limit(limit)
        .all()
    )


def search_flights(
    db: Session,
    source: str | None = None,
    destination: str | None = None,
    skip: int = 0,
    limit: int = 100,
) -> list[Flight]:
    """
    Search flights by source and/or destination.

    Matching is case-insensitive and uses partial (substring) matching
    so a search for "new" matches "New York". Either parameter may be
    omitted; omitting both is equivalent to `list_flights`.
    """
    query = db.query(Flight)

    if source:
        query = query.filter(Flight.source.ilike(f"%{source.strip()}%"))
    if destination:
        query = query.filter(Flight.destination.ilike(f"%{destination.strip()}%"))

    return (
        query.order_by(Flight.departure_time.asc()).offset(skip).limit(limit).all()
    )


def update_flight(db: Session, flight_id: str, flight_in: FlightUpdate) -> Flight:
    """
    Apply a partial update to an existing flight.

    Only fields explicitly set on `flight_in` are modified (via
    `model_dump(exclude_unset=True)`), so omitted fields are left as-is.

    If `total_seats` is included in the update, `available_seats` is
    reconciled to preserve the number of seats already booked:

        booked_seats = old_total_seats - old_available_seats
        new_available_seats = new_total_seats - booked_seats

    Raises:
        FlightNotFoundError: if no flight with that ID exists.
        InvalidSeatUpdateError: if the new total would be less than the
            number of seats already booked.
        DuplicateFlightNumberError: if changing `flight_number` collides
            with another existing flight.
    """
    flight = get_flight(db, flight_id)

    update_data = flight_in.model_dump(exclude_unset=True)

    if "total_seats" in update_data:
        booked_seats = flight.total_seats - flight.available_seats
        new_total_seats = update_data["total_seats"]

        if new_total_seats < booked_seats:
            raise InvalidSeatUpdateError(
                f"Cannot reduce total_seats to {new_total_seats}: "
                f"{booked_seats} seats are already booked."
            )

        flight.available_seats = new_total_seats - booked_seats

    for field, value in update_data.items():
        setattr(flight, field, value)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise DuplicateFlightNumberError(
            f"A flight with number '{update_data.get('flight_number')}' "
            "already exists."
        ) from None

    db.refresh(flight)
    return flight


def delete_flight(db: Session, flight_id: str) -> None:
    """
    Delete a flight by ID.

    Raises:
        FlightNotFoundError: if no flight with that ID exists.
        FlightHasBookingsError: if the flight has one or more bookings
            referencing it. The `bookings.flight_id` foreign key does not
            cascade on delete, by design - see `Flight.bookings` for why.
            Bookings must be cancelled and, if a hard delete is truly
            desired, handled via a separate archival process rather than
            falling through this endpoint.
    """
    flight = get_flight(db, flight_id)
    db.delete(flight)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise FlightHasBookingsError(
            f"Flight '{flight_id}' cannot be deleted because it has "
            "existing bookings."
        ) from None
