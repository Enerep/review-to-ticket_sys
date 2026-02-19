import base64
import hashlib
import hmac
import secrets
from collections import defaultdict, deque
from datetime import datetime, timedelta
from time import monotonic
from typing import Any

import httpx
from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.models import Restaurant, Review, Ticket, User
from app.schemas import (
    AuthLoginRequest,
    AuthRegisterRequest,
    AuthTokenResponse,
    CurrentUserOut,
    RestaurantAttachRequest,
    RestaurantOut,
    ReviewCreate,
    ReviewCreateResponse,
    ReviewOut,
    ReviewSyncRequest,
    ReviewSyncResponse,
    TicketAssignUpdate,
    TicketListItem,
    TicketOut,
    TicketStatusUpdate,
)

app = FastAPI(title="ServiceLoop API", version="0.1.0")
security = HTTPBearer()
request_windows: dict[str, deque[float]] = defaultdict(deque)
sync_last_requests: dict[str, float] = {}
allowed_origins = {
    "http://localhost:3000",
    "http://127.0.0.1:3000",
}

try:
    from passlib.context import CryptContext

    legacy_pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
except Exception:  # pragma: no cover - optional legacy support
    legacy_pwd_context = None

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


@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    if request.url.path == "/health" or request.method.upper() == "OPTIONS":
        return await call_next(request)

    limit = settings.rate_limit_max_requests
    window = settings.rate_limit_window_seconds
    client_id = request.client.host if request.client else "unknown"
    now = monotonic()
    request_origin = request.headers.get("origin", "")

    def with_cors(response: JSONResponse) -> JSONResponse:
        if request_origin in allowed_origins:
            response.headers["Access-Control-Allow-Origin"] = request_origin
            response.headers["Access-Control-Allow-Credentials"] = "true"
            response.headers["Vary"] = "Origin"
        return response

    if request.url.path == "/reviews/sync" and request.method.upper() == "POST":
        cooldown = settings.sync_reviews_cooldown_seconds
        last_called = sync_last_requests.get(client_id)
        if last_called is not None:
            elapsed = now - last_called
            if elapsed < cooldown:
                retry_after = max(1, int(cooldown - elapsed))
                return with_cors(
                    JSONResponse(
                        status_code=429,
                        content={
                            "detail": f"Sync can be triggered once every {cooldown} seconds."
                        },
                        headers={
                            "Retry-After": str(retry_after),
                            "X-Sync-Cooldown": str(cooldown),
                        },
                    )
                )
        sync_last_requests[client_id] = now

    bucket = request_windows[client_id]
    cutoff = now - window

    while bucket and bucket[0] <= cutoff:
        bucket.popleft()

    if len(bucket) >= limit:
        reset_seconds = int(window - (now - bucket[0])) if bucket else window
        return with_cors(
            JSONResponse(
                status_code=429,
                content={"detail": "Rate limit exceeded"},
                headers={
                    "Retry-After": str(max(1, reset_seconds)),
                    "X-RateLimit-Limit": str(limit),
                    "X-RateLimit-Remaining": "0",
                    "X-RateLimit-Reset": str(max(1, reset_seconds)),
                },
            )
        )

    bucket.append(now)
    response = await call_next(request)

    remaining = max(0, limit - len(bucket))
    reset_seconds = int(window - (now - bucket[0])) if bucket else window
    response.headers["X-RateLimit-Limit"] = str(limit)
    response.headers["X-RateLimit-Remaining"] = str(remaining)
    response.headers["X-RateLimit-Reset"] = str(max(1, reset_seconds))
    return response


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


async def create_review_and_ticket(
    *,
    db: AsyncSession,
    restaurant_id: int,
    rating: int,
    text: str | None,
    reviewer: str | None,
) -> tuple[Review, Ticket]:
    urgency_level = get_urgency_level(rating)
    review = Review(
        restaurant_id=restaurant_id,
        rating=rating,
        text=text,
        reviewer=reviewer,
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
    await db.flush()
    return review, ticket


def hash_password(password: str) -> str:
    iterations = 210_000
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    salt_b64 = base64.b64encode(salt).decode("utf-8")
    hash_b64 = base64.b64encode(dk).decode("utf-8")
    return f"pbkdf2_sha256${iterations}${salt_b64}${hash_b64}"


def verify_password(plain_password: str, password_hash: str) -> bool:
    if password_hash.startswith("pbkdf2_sha256$"):
        try:
            _, iterations_str, salt_b64, hash_b64 = password_hash.split("$", 3)
            iterations = int(iterations_str)
            salt = base64.b64decode(salt_b64.encode("utf-8"))
            expected = base64.b64decode(hash_b64.encode("utf-8"))
            actual = hashlib.pbkdf2_hmac(
                "sha256", plain_password.encode("utf-8"), salt, iterations
            )
            return hmac.compare_digest(actual, expected)
        except Exception:
            return False

    # Backward compatibility for old bcrypt hashes.
    if legacy_pwd_context is None:
        return False
    try:
        return legacy_pwd_context.verify(plain_password, password_hash)
    except Exception:
        return False


def create_access_token(user: User) -> str:
    expires_delta = timedelta(minutes=settings.access_token_expire_minutes)
    expire = datetime.utcnow() + expires_delta
    payload = {
        "sub": str(user.id),
        "restaurant_id": user.restaurant_id,
        "exp": expire,
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db),
) -> User:
    token = credentials.credentials
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid authentication credentials",
    )
    try:
        payload = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
        user_id = payload.get("sub")
        if user_id is None:
            raise credentials_exception
    except JWTError as exc:
        raise credentials_exception from exc

    user = await db.get(User, int(user_id))
    if user is None:
        raise credentials_exception
    return user


@app.get("/health")
async def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/auth/register", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: AuthRegisterRequest,
    db: AsyncSession = Depends(get_db),
) -> AuthTokenResponse:
    existing = await db.execute(select(User.id).where(User.email == payload.email.lower()))
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(status_code=400, detail="Email already registered")

    user = User(
        email=payload.email.lower(),
        password_hash=hash_password(payload.password),
        restaurant_id=None,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return AuthTokenResponse(access_token=create_access_token(user))


@app.post("/auth/login", response_model=AuthTokenResponse)
async def login(
    payload: AuthLoginRequest,
    db: AsyncSession = Depends(get_db),
) -> AuthTokenResponse:
    result = await db.execute(select(User).where(User.email == payload.email.lower()))
    user = result.scalar_one_or_none()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    return AuthTokenResponse(access_token=create_access_token(user))


@app.get("/auth/me", response_model=CurrentUserOut)
async def get_me(current_user: User = Depends(get_current_user)) -> CurrentUserOut:
    return CurrentUserOut(
        id=current_user.id,
        email=current_user.email,
        restaurant_id=current_user.restaurant_id,
    )


@app.post("/me/restaurant", response_model=RestaurantOut, status_code=status.HTTP_201_CREATED)
async def create_my_restaurant(
    payload: RestaurantAttachRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> RestaurantOut:
    if current_user.restaurant_id is not None:
        raise HTTPException(
            status_code=409,
            detail="Only one restaurant is supported for now. Multi-location support will be added later.",
        )

    restaurant = Restaurant(name=payload.name, google_place_id=payload.google_place_id)
    db.add(restaurant)
    await db.flush()
    current_user.restaurant_id = restaurant.id
    await db.commit()
    await db.refresh(restaurant)
    return restaurant


@app.post("/reviews", response_model=ReviewCreateResponse, status_code=status.HTTP_201_CREATED)
async def create_review(
    payload: ReviewCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ReviewCreateResponse:
    if current_user.restaurant_id is None:
        raise HTTPException(status_code=400, detail="Please add your restaurant first.")

    review, ticket = await create_review_and_ticket(
        db=db,
        restaurant_id=current_user.restaurant_id,
        rating=payload.rating,
        text=payload.text,
        reviewer=payload.reviewer,
    )
    await db.commit()
    await db.refresh(review)
    await db.refresh(ticket)
    return ReviewCreateResponse(
        review=ReviewOut.model_validate(review),
        ticket=TicketOut.model_validate(ticket),
    )


@app.get("/tickets", response_model=list[TicketListItem])
async def list_tickets(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[TicketListItem]:
    if current_user.restaurant_id is None:
        return []

    result = await db.execute(
        select(Ticket, Review)
        .join(Review, Review.id == Ticket.review_id)
        .where(Review.restaurant_id == current_user.restaurant_id)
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
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TicketOut:
    result = await db.execute(
        select(Ticket)
        .join(Review, Review.id == Ticket.review_id)
        .where(Ticket.id == ticket_id, Review.restaurant_id == current_user.restaurant_id)
    )
    ticket = result.scalar_one_or_none()
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found")

    ticket.status = payload.status
    await db.commit()
    await db.refresh(ticket)
    return ticket


@app.post("/reviews/sync", response_model=ReviewSyncResponse)
async def sync_reviews(
    payload: ReviewSyncRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ReviewSyncResponse:
    if current_user.restaurant_id is None:
        raise HTTPException(status_code=400, detail="Please add your restaurant first.")

    if not settings.apify_api_token:
        raise HTTPException(status_code=500, detail="APIFY_API_TOKEN is not configured")

    restaurant = await db.get(Restaurant, current_user.restaurant_id)
    if restaurant is None:
        raise HTTPException(status_code=404, detail="Restaurant not found")

    source_url = payload.google_maps_url or restaurant.google_place_id
    if not source_url:
        raise HTTPException(
            status_code=400,
            detail="Missing Google Maps URL. Provide google_maps_url or save it in restaurant.google_place_id.",
        )

    run_input = {
        "startUrls": [{"url": source_url}],
        "maxReviews": payload.max_reviews,
        "reviewsSort": "newest",
        "language": "en",
        "reviewsOrigin": "all",
        "personalData": True,
    }

    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            run_response = await client.post(
                f"https://api.apify.com/v2/acts/{settings.apify_actor_id}/runs",
                params={"token": settings.apify_api_token, "waitForFinish": 120},
                json=run_input,
            )
            run_response.raise_for_status()
            run_data = run_response.json().get("data", {})
            dataset_id = run_data.get("defaultDatasetId")
            if not dataset_id:
                raise HTTPException(status_code=502, detail="Apify run returned no dataset")

            dataset_response = await client.get(
                f"https://api.apify.com/v2/datasets/{dataset_id}/items",
                params={"token": settings.apify_api_token, "clean": "true", "format": "json"},
            )
            dataset_response.raise_for_status()
            raw_items: list[dict[str, Any]] = dataset_response.json()
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"Apify request failed: {exc}") from exc

    extracted_reviews: list[dict[str, Any]] = []
    for item in raw_items:
        if isinstance(item.get("reviews"), list):
            extracted_reviews.extend(item["reviews"])
        else:
            extracted_reviews.append(item)

    inserted = 0
    skipped = 0
    for item in extracted_reviews[: payload.max_reviews]:
        rating = item.get("stars") or item.get("rating")
        text = item.get("text") or item.get("reviewText")
        reviewer = item.get("name") or item.get("reviewer")
        if not isinstance(rating, int) or rating < 1 or rating > 5:
            skipped += 1
            continue

        dedupe_result = await db.execute(
            select(Review.id).where(
                Review.restaurant_id == current_user.restaurant_id,
                Review.rating == rating,
                Review.text == text,
                Review.reviewer == reviewer,
            )
        )
        if dedupe_result.scalar_one_or_none() is not None:
            skipped += 1
            continue

        await create_review_and_ticket(
            db=db,
            restaurant_id=current_user.restaurant_id,
            rating=rating,
            text=text,
            reviewer=reviewer,
        )
        inserted += 1

    await db.commit()
    return ReviewSyncResponse(inserted=inserted, skipped=skipped)


@app.patch("/tickets/{ticket_id}/assign", response_model=TicketOut)
async def assign_ticket(
    ticket_id: int,
    payload: TicketAssignUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TicketOut:
    result = await db.execute(
        select(Ticket)
        .join(Review, Review.id == Ticket.review_id)
        .where(Ticket.id == ticket_id, Review.restaurant_id == current_user.restaurant_id)
    )
    ticket = result.scalar_one_or_none()
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found")

    ticket.assigned_to = payload.assigned_to
    await db.commit()
    await db.refresh(ticket)
    return ticket
