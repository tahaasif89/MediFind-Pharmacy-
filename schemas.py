"""Pydantic schemas - automatic request validation (a key FastAPI feature)."""
from pydantic import BaseModel, ConfigDict, Field


class LoginIn(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    password: str = Field(min_length=3, max_length=100)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str


class StockIn(BaseModel):
    """Body for POST /api/pharmacy/stocks - wrong types are rejected automatically."""
    medicine_id: int = Field(gt=0)
    qty: int = Field(ge=0, le=10000)
    price: float = Field(gt=0, le=1_000_000)


class StockOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    medicine_id: int
    qty: int
    price: float
