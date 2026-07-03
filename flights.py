"""
Flights router.

Public endpoints (no auth required):
    GET  /api/v1/flights/          - list all flights (paginated)
    GET  /api/v1/flights/search    - search by source and/or destination
    GET  /api/v1/flights/{id}      - fetch a single flight

Admin-only endpoints (require a valid JWT for a user with is_admin=True):
    POST   /api/v1/flights/        - add a new flight
    PUT    /api/v1/flights/{id}    - update a flight
    DELETE /api/v1/flights/{id}    - remove a flight

IMPORTANT (route ordering): `/search` is declared before `/{flight_id}`.
FastAPI matches routes in declaration order, so if `/{flight_id}` were
declared first, a request to `/search` would be incorrectly captured by
it (with "search" treated as a flight ID) and fail lookup instead of
reaching the search handler.
"""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.schemas.flight import FlightCreate, FlightResponse, FlightUpdate
from app.services import flight_service
from app.utils.dependencies import get_current_admin_user

router = APIRouter(prefix="/flights", tags=["Flights"])


# --------------------------------------------------------------------------
# Public read endpoints
# --------------------------------------------------------------------------


@router.get(
    "/",
    response_model=list[FlightResponse],
    summary="List all flights",
)
def list_flights(
    skip: int = Query(default=0, ge=0, description="Number of records to skip"),
    limit: int = Query(
        default=100, ge=1, le=500, description="Max number of records to return"
    ),
    db: Session = Depends(get_db),
) -> list[FlightResponse]:
    """Return a paginated list of all flights, soonest departure first."""
    return flight_service.list_flights(db, skip=skip, limit=limit)


@router.get(
    "/search",
    response_model=list[FlightResponse],
    summary="Search flights by source and/or destination",
)
def search_flights(
    source: str | None = Query(
        default=None, description="Origin city/airport (partial, case-insensitive)"
    ),
    destination: str | None = Query(
        default=None,
        description="Destination city/airport (partial, case-insensitive)",
    ),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
) -> list[FlightResponse]:
    """
    Search flights. Both `source` and `destination` are optional and can
    be combined; omitting both returns all flights (same as the list
    endpoint). Matching is case-insensitive and substring-based.
    """
    return flight_service.search_flights(
        db, source=source, destination=destination, skip=skip, limit=limit
    )


@router.get(
    "/{flight_id}",
    response_model=FlightResponse,
    summary="Get a single flight by ID",
)
def get_flight(flight_id: str, db: Session = Depends(get_db)) -> FlightResponse:
    """Fetch one flight's details by its ID."""
    try:
        return flight_service.get_flight(db, flight_id)
    except flight_service.FlightNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


# --------------------------------------------------------------------------
# Admin-only write endpoints
# --------------------------------------------------------------------------


@router.post(
    "/",
    response_model=FlightResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add a new flight (admin only)",
)
def create_flight(
    flight_in: FlightCreate,
    db: Session = Depends(get_db),
    _admin: User = Depends(get_current_admin_user),
) -> FlightResponse:
    """Create a new flight. Requires administrator privileges."""
    try:
        return flight_service.create_flight(db, flight_in)
    except flight_service.DuplicateFlightNumberError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc


@router.put(
    "/{flight_id}",
    response_model=FlightResponse,
    summary="Update a flight (admin only)",
)
def update_flight(
    flight_id: str,
    flight_in: FlightUpdate,
    db: Session = Depends(get_db),
    _admin: User = Depends(get_current_admin_user),
) -> FlightResponse:
    """Partially update a flight's fields. Requires administrator privileges."""
    try:
        return flight_service.update_flight(db, flight_id, flight_in)
    except flight_service.FlightNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except flight_service.InvalidSeatUpdateError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    except flight_service.DuplicateFlightNumberError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc


@router.delete(
    "/{flight_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a flight (admin only)",
)
def delete_flight(
    flight_id: str,
    db: Session = Depends(get_db),
    _admin: User = Depends(get_current_admin_user),
) -> None:
    """Delete a flight. Requires administrator privileges."""
    try:
        flight_service.delete_flight(db, flight_id)
    except flight_service.FlightNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except flight_service.FlightHasBookingsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc
