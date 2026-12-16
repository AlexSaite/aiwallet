from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

import app.models.agent
import app.models.app_setting
import app.models.user
from app.api import admin, agent_pay, agent, auth, payments, yoomoney_auth
from app.config import settings
from app.database import Base, engine

Base.metadata.create_all(bind=engine)

from app.mcp_server import mcp

mcp_app = mcp.http_app(path="/")

app = FastAPI(title="AI Payment Wallet", debug=settings.DEBUG, lifespan=mcp_app.lifespan)
app.mount("/mcp", mcp_app)

_cors_origins = settings.cors_origins()
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins or ["*"],
    allow_credentials=bool(_cors_origins),
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(auth.router)
app.include_router(payments.router)
app.include_router(agent.router)
app.include_router(yoomoney_auth.router)
app.include_router(agent_pay.router)
app.include_router(admin.router)


@app.get("/.well-known/agent-payments.json")
def agent_payments_manifest():
    from app.services.agent_pay import build_info_manifest

    return build_info_manifest()


@app.get("/")
def root():
    return {"message": "AI Payment Wallet API", "status": "running"}
