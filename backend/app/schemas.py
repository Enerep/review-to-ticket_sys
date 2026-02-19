from datetime import datetime

from pydantic import BaseModel, Field


class RestaurantCreate(BaseModel):
    name: str = Field(min_length=1)
    google_place_id: str | None = None


class RestaurantOut(BaseModel):
    id: int
    name: str
    google_place_id: str | None = None

    model_config = {"from_attributes": True}


class ReviewCreate(BaseModel):
    rating: int = Field(ge=1, le=5)
    text: str | None = None
    reviewer: str | None = None


class ReviewOut(BaseModel):
    id: int
    restaurant_id: int
    rating: int
    text: str | None = None
    reviewer: str | None = None
    created_at: datetime
    urgency_level: str | None = None

    model_config = {"from_attributes": True}


class TicketOut(BaseModel):
    id: int
    review_id: int
    assigned_to: str | None = None
    status: str
    sla_deadline: datetime | None = None
    notes: str | None = None

    model_config = {"from_attributes": True}


class TicketListItem(BaseModel):
    id: int
    review_id: int
    rating: int
    review_text: str | None = None
    urgency: str | None = None
    status: str
    assigned_to: str | None = None


class ReviewCreateResponse(BaseModel):
    review: ReviewOut
    ticket: TicketOut


class TicketStatusUpdate(BaseModel):
    status: str = Field(min_length=1)


class TicketAssignUpdate(BaseModel):
    assigned_to: str = Field(min_length=1)


class AuthRegisterRequest(BaseModel):
    email: str
    password: str = Field(min_length=8)


class AuthLoginRequest(BaseModel):
    email: str
    password: str


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class CurrentUserOut(BaseModel):
    id: int
    email: str
    restaurant_id: int | None


class RestaurantAttachRequest(BaseModel):
    name: str = Field(min_length=1)
    google_place_id: str | None = None


class ReviewSyncRequest(BaseModel):
    google_maps_url: str | None = None
    max_reviews: int = Field(default=5, ge=1, le=20)


class ReviewSyncResponse(BaseModel):
    inserted: int
    skipped: int
