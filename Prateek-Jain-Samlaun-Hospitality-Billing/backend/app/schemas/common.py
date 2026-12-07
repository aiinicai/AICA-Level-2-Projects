from typing import Any, Optional

from pydantic import BaseModel, Field


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str
    username: str


class LoginRequest(BaseModel):
    username: str
    password: str


class Message(BaseModel):
    message: str


class UserOut(BaseModel):
    username: str
    role: str
    active: bool = True


class UserCreate(BaseModel):
    username: str
    password: str
    role: str = Field(pattern="^(admin|cashier|staff|kot|waiter)$")
    active: bool = True
