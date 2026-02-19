import base64
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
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
    RestaurantCreate,
    RestaurantOut,
    ReviewCreate,
    ReviewCreateResponse,
    ReviewOut,
    TicketAssignUpdate,
    TicketListItem,
    TicketOut,
    TicketStatusUpdate,
)

app = FastAPI(title="ServiceLoop API", version="0.1.0")
security = HTTPBearer()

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

    restaurant = await db.get(Restaurant, payload.restaurant_id)
    if restaurant is None:
        raise HTTPException(status_code=404, detail="Restaurant not found")

    user = User(
        email=payload.email.lower(),
        password_hash=hash_password(payload.password),
        restaurant_id=payload.restaurant_id,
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
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ReviewCreateResponse:
    urgency_level = get_urgency_level(payload.rating)
    review = Review(
        restaurant_id=current_user.restaurant_id,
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
async def list_tickets(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[TicketListItem]:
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
