from datetime import datetime, timedelta

from fastapi import Depends, FastAPI, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import Restaurant, Review, Ticket
from app.schemas import (
    RestaurantCreate,
    RestaurantOut,
    ReviewCreate,
    ReviewCreateResponse,
    ReviewOut,
    TicketOut,
    TicketStatusUpdate,
)

app = FastAPI(title="ServiceLoop API", version="0.1.0")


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


@app.get("/tickets", response_model=list[TicketOut])
async def list_tickets(db: AsyncSession = Depends(get_db)) -> list[TicketOut]:
    result = await db.execute(select(Ticket).order_by(Ticket.id.desc()))
    return list(result.scalars().all())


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
