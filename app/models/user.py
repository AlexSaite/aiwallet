from sqlalchemy import Column, DateTime, Integer, String
from sqlalchemy.sql import func

from app.database import Base

KOPECKS_PER_RUB = 100

DEFAULT_BALANCE_LIMIT_KOP = 1_500_000
DEFAULT_MONTHLY_LIMIT_KOP = 4_000_000


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    tinkoff_id = Column(String(100), unique=True, index=True, nullable=False)
    phone = Column(String(20), nullable=True)
    name = Column(String(100), nullable=True)

    kyc_level = Column(String(20), default="anonymous")
    balance_limit = Column(Integer, default=DEFAULT_BALANCE_LIMIT_KOP)
    monthly_limit = Column(Integer, default=DEFAULT_MONTHLY_LIMIT_KOP)

    current_balance = Column(Integer, default=0)
    monthly_turnover = Column(Integer, default=0)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
