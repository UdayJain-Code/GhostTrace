from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from .. import config, seed, throttle, views
from ..db import Session, get_db
from ..errors import AppError, not_found
from ..models import User
from ..security import check_password, current_user, end_session, session_user, start_session

router = APIRouter(prefix="/api/auth", tags=["Sign in"])


class Login(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=200)


class DemoLogin(BaseModel):
    role: str = Field(pattern="^(OWNER|ANALYST)$")


@router.post("/login")
def login(body: Login, response: Response, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    throttle.check(email)
    user = db.scalar(select(User).where(User.email == email))
    if user is None or not check_password(body.password, user.password_hash):
        throttle.failed(email)
        raise AppError(401, "WRONG_LOGIN", "That email and password don't match an account.")
    start_session(response, user)
    return views.user(user)


@router.get("/options")
def options():
    return {"demo": config.DEMO_MODE}


@router.post("/demo")
def demo_login(body: DemoLogin, response: Response, db: Session = Depends(get_db)):
    """One-click sign-in for judges. Turn off with DEMO_MODE=0."""
    if not config.DEMO_MODE:
        raise not_found("Demo sign-in")
    user = db.scalar(select(User).where(User.role == body.role).order_by(User.created_at))
    if user is None:
        raise AppError(409, "NOT_SEEDED", "Demo accounts are missing. Run: python -m app.seed")
    start_session(response, user)
    return views.user(user)


@router.post("/demo/reset")
def reset_demo(response: Response, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Puts the demo workspace back to its starting data and signs the same role in again."""
    if not config.DEMO_MODE:
        raise not_found("Demo reset")
    role = user.role
    seed.reset(db)
    seed.seed(db)
    fresh = db.scalar(select(User).where(User.role == role).order_by(User.created_at))
    start_session(response, fresh)
    return views.user(fresh)


@router.post("/logout", status_code=204)
def logout(response: Response):
    end_session(response)


@router.get("/session")
def session(user: User | None = Depends(session_user)):
    """Who is signed in, or null."""
    return {"user": views.user(user) if user else None, "demo": config.DEMO_MODE}


@router.get("/me")
def me(user: User = Depends(current_user)):
    return views.user(user)
