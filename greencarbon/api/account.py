"""Sign-in routes: log in for a token, see who is signed in, and whether demo mode is on."""

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field as Param

from ..auth import authenticate, demo_enabled, issue_token
from .platform import current_actor

router = APIRouter(prefix="/auth")


class Credentials(BaseModel):
    username: str = Param(min_length=1, max_length=100)
    password: str = Param(min_length=1, max_length=200)


class Session(BaseModel):
    token: str
    actor: str
    role: str


class Me(BaseModel):
    actor: str
    role: str


@router.get("/config")
def config():
    return {"demo": demo_enabled()}


@router.post("/login", response_model=Session)
def login(body: Credentials, request: Request):
    client = request.client.host if request.client else ""
    actor = authenticate(body.username, body.password, client)
    if not actor:
        # Same message for a wrong name, a wrong password or a locked account.
        raise HTTPException(401, "Wrong username or password, or too many attempts.")
    return Session(token=issue_token(actor), actor=actor, role=actor.role)


@router.get("/me", response_model=Me)
def me(actor=Depends(current_actor)):
    return Me(actor=actor, role=actor.role)
