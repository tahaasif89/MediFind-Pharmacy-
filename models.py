"""Database models (tables)."""
from datetime import date, datetime

from sqlalchemy import (JSON, Date, DateTime, Float, ForeignKey, Integer,
                        String, Text, UniqueConstraint)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(50), unique=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(20))  # admin | pharmacy
    pharmacy_id: Mapped[int | None] = mapped_column(ForeignKey("pharmacies.id"), nullable=True)
    pharmacy: Mapped["Pharmacy"] = relationship(foreign_keys=[pharmacy_id])


class Medicine(Base):
    __tablename__ = "medicines"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    brand_name: Mapped[str] = mapped_column(String(100), index=True)
    generic_name: Mapped[str] = mapped_column(String(150), index=True)
    manufacturer: Mapped[str] = mapped_column(String(100))
    strength: Mapped[str] = mapped_column(String(60))
    dosage_form: Mapped[str] = mapped_column(String(40))
    indication: Mapped[str] = mapped_column(Text)
    prescription_required: Mapped[str] = mapped_column(String(5))  # Yes / No
    reference_price: Mapped[float] = mapped_column(Float)          # PKR per strip/bottle
    price_source: Mapped[str] = mapped_column(String(20))          # dataset | approx


class Pharmacy(Base):
    __tablename__ = "pharmacies"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    area: Mapped[str] = mapped_column(String(100))
    city: Mapped[str] = mapped_column(String(50), index=True)
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    phone: Mapped[str] = mapped_column(String(30))
    open_hours: Mapped[str] = mapped_column(String(60), default="9:00 AM - 11:00 PM")
    stocks: Mapped[list["Stock"]] = relationship(back_populates="pharmacy")


class Stock(Base):
    __tablename__ = "stocks"
    __table_args__ = (UniqueConstraint("pharmacy_id", "medicine_id"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    pharmacy_id: Mapped[int] = mapped_column(ForeignKey("pharmacies.id", ondelete="CASCADE"))
    medicine_id: Mapped[int] = mapped_column(ForeignKey("medicines.id", ondelete="CASCADE"))
    qty: Mapped[int] = mapped_column(Integer, default=0)
    price: Mapped[float] = mapped_column(Float)                    # current selling price
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    pharmacy: Mapped["Pharmacy"] = relationship(back_populates="stocks")
    medicine: Mapped["Medicine"] = relationship()

    history: Mapped[list["StockHistory"]] = relationship(back_populates="stock")


class StockHistory(Base):
    """Daily stock quantity snapshot - used by the shortage forecast model."""
    __tablename__ = "stock_history"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    stock_id: Mapped[int] = mapped_column(ForeignKey("stocks.id", ondelete="CASCADE"))
    day: Mapped[date] = mapped_column(Date, index=True)
    qty: Mapped[int] = mapped_column(Integer)
    stock: Mapped["Stock"] = relationship(back_populates="history")


class PriceAlert(Base):
    """Created automatically by the AI price-check when a pharmacy overcharges."""
    __tablename__ = "price_alerts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    medicine_id: Mapped[int] = mapped_column(ForeignKey("medicines.id", ondelete="CASCADE"))
    pharmacy_id: Mapped[int] = mapped_column(ForeignKey("pharmacies.id", ondelete="CASCADE"))
    price: Mapped[float] = mapped_column(Float)
    expected_price: Mapped[float] = mapped_column(Float)
    extra_percent: Mapped[float] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    medicine: Mapped["Medicine"] = relationship()
    pharmacy: Mapped["Pharmacy"] = relationship()


class AnalysisCache(Base):
    """Stores last AI run summary (nice for the admin panel and for debugging)."""
    __tablename__ = "analysis_runs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(30))                  # price_check | forecast
    result: Mapped[dict] = mapped_column(JSON)
    ran_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
