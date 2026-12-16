from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.sql import func

from app.database import Base


class AgentUser(Base):
    __tablename__ = "agent_users"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    api_key_hash = Column(String(64), unique=True, index=True, nullable=False)
    api_key_prefix = Column(String(12), nullable=False)
    deposit_label = Column(String(32), unique=True, index=True, nullable=False)
    current_balance = Column(Integer, default=0)
    monthly_turnover = Column(Integer, default=0)
    monthly_limit = Column(Integer, default=4_000_000)
    is_active = Column(Boolean, default=True)
    wallet_number = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class AgentPayment(Base):
    __tablename__ = "agent_payments"

    id = Column(Integer, primary_key=True, index=True)
    agent_id = Column(Integer, ForeignKey("agent_users.id"), index=True, nullable=False)
    kind = Column(String(32), nullable=False)
    merchant_ref = Column(String(200), nullable=True)
    amount_net_kop = Column(Integer, nullable=False)
    fee_kop = Column(Integer, nullable=False)
    amount_total_kop = Column(Integer, nullable=False)
    status = Column(String(16), default="pending", index=True)
    yoomoney_operation_id = Column(String(64), nullable=True)
    idempotency_key = Column(String(128), unique=True, nullable=True)
    error = Column(String(500), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class AgentDeposit(Base):
    __tablename__ = "agent_deposits"

    id = Column(Integer, primary_key=True, index=True)
    agent_id = Column(Integer, ForeignKey("agent_users.id"), index=True, nullable=False)
    yoomoney_operation_id = Column(String(64), unique=True, nullable=False)
    amount_kop = Column(Integer, nullable=False)
    source = Column(String(16), default="label", nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
