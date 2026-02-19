from datetime import datetime, timedelta

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import Restaurant, Review, Ticket
from app.schemas import (
    RestaurantCreate,
    RestaurantOut,
    TicketAssignUpdate,
    TicketListItem,
    ReviewCreate,
    ReviewCreateResponse,
    ReviewOut,
    TicketOut,
    TicketStatusUpdate,
)

app = FastAPI(title="ServiceLoop API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_urgency_level(rating: int) -> str:
    if rating <= 2:
        return "critical"
    if rating == 3:
        return "medium"
    return "low"


def get_sla_deadline(urgency_level: str) -> datetime:
    # DB column is TIMESTAMP WITHOUT TIME ZONE, so keep this naive.
    now = datetime.utcnow()
    if urgency_level == "critical":
        return now + timedelta(hours=24)
    if urgency_level == "medium":
        return now + timedelta(hours=48)
    return now + timedelta(hours=72)


@app.get("/health")
async def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/restaurants", response_model=RestaurantOut, status_code=status.HTTP_201_CREATED)
async def create_restaurant(
    payload: RestaurantCreate,
    db: AsyncSession = Depends(get_db),
) -> RestaurantOut:
    restaurant = Restaurant(name=payload.name, google_place_id=payload.google_place_id)
    db.add(restaurant)
    await db.commit()
    await db.refresh(restaurant)
    return restaurant


@app.post("/reviews", response_model=ReviewCreateResponse, status_code=status.HTTP_201_CREATED)
async def create_review(
    payload: ReviewCreate,
    db: AsyncSession = Depends(get_db),
) -> ReviewCreateResponse:
    restaurant_result = await db.execute(
        select(Restaurant.id).where(Restaurant.id == payload.restaurant_id)
    )
    if restaurant_result.scalar_one_or_none() is None:
        raise HTTPException(status_code=404, detail="Restaurant not found")

    urgency_level = get_urgency_level(payload.rating)
    review = Review(
        restaurant_id=payload.restaurant_id,
        rating=payload.rating,
        text=payload.text,
        reviewer=payload.reviewer,
        urgency_level=urgency_level,
    )
    db.add(review)
    await db.flush()

    ticket = Ticket(
        review_id=review.id,
        status="open",
        sla_deadline=get_sla_deadline(urgency_level),
    )
    db.add(ticket)
    await db.commit()
    await db.refresh(review)
    await db.refresh(ticket)
    return ReviewCreateResponse(
        review=ReviewOut.model_validate(review),
        ticket=TicketOut.model_validate(ticket),
    )


@app.get("/tickets", response_model=list[TicketListItem])
async def list_tickets(db: AsyncSession = Depends(get_db)) -> list[TicketListItem]:
    result = await db.execute(
        select(Ticket, Review)
        .join(Review, Review.id == Ticket.review_id)
        .order_by(Ticket.id.desc())
    )

    rows = result.all()
    return [
        TicketListItem(
            id=ticket.id,
            review_id=ticket.review_id,
            rating=review.rating,
            review_text=review.text,
            urgency=review.urgency_level,
            status=ticket.status,
            assigned_to=ticket.assigned_to,
        )
        for ticket, review in rows
    ]


@app.patch("/tickets/{ticket_id}/status", response_model=TicketOut)
async def update_ticket_status(
    ticket_id: int,
    payload: TicketStatusUpdate,
    db: AsyncSession = Depends(get_db),
) -> TicketOut:
    ticket = await db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found")

    ticket.status = payload.status
    await db.commit()
    await db.refresh(ticket)
    return ticket


@app.patch("/tickets/{ticket_id}/assign", response_model=TicketOut)
async def assign_ticket(
    ticket_id: int,
    payload: TicketAssignUpdate,
    db: AsyncSession = Depends(get_db),
) -> TicketOut:
    ticket = await db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found")

    ticket.assigned_to = payload.assigned_to
    await db.commit()
    await db.refresh(ticket)
    return ticket
