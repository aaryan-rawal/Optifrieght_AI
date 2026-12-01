from fastapi import FastAPI, Request
from contextlib import asynccontextmanager
import asyncio
import logging
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from app.config import settings
from app.api.auth import router as auth_router
from app.api.routes import router as routes_router
from app.api.cargo import router as cargo_router
from app.api.matching import router as matching_router
from app.api.shipments import router as shipments_router
from app.api.fleet import router as fleet_router
from app.api.admin import router as admin_router
from app.api.integrations import router as integrations_router
from app.api.billing import router as billing_router
from app.api.documents import router as documents_router
from app.api.driver_verification import router as driver_verification_router
from app.api.workflows import router as workflows_router
from app.api.delivery_proofs import router as delivery_proofs_router
from app.api.enforcement import router as enforcement_router

@asynccontextmanager
async def lifespan(app: FastAPI):
    from app.services.otp_verification import configuration_problems
    log = logging.getLogger("uvicorn.error")
    problems = configuration_problems()
    if problems:
        log.warning("Phone verification (SMS OTP) is NOT ready: %s", " ".join(problems))
    else:
        log.info("Phone verification (SMS OTP) is ready via %s.", settings.effective_sms_provider)
    from app.services.driver_compliance_monitor import monitor_loop
    task = asyncio.create_task(monitor_loop())
    try:
        yield
    finally:
        task.cancel()
        try: await task
        except asyncio.CancelledError: pass
        from app.db import dispose_engine
        await dispose_engine()

app = FastAPI(
    lifespan=lifespan,
    title="OptiFreight AI — Intelligent Freight Optimization",
    version="1.0.0",
    description="Post-delivery backhaul cargo matching with fail-closed deterministic eligibility rules.",
)

_PRIVATE_IDENTITY_FIELDS = {
    "aadhaar_number", "pan_number", "license_number", "driving_license_number",
    "gstin", "cin", "passport_number",
}


def sanitize_validation_errors(errors: list[dict], redact_all_inputs: bool = False) -> list[dict]:
    sanitized = []
    for error in errors:
        item = dict(error)
        if redact_all_inputs or any(
            str(part).casefold() in _PRIVATE_IDENTITY_FIELDS for part in item.get("loc", ())
        ):
            item.pop("input", None)
        sanitized.append(item)
    return sanitized


@app.exception_handler(RequestValidationError)
async def request_validation_error_handler(_request: Request, exc: RequestValidationError):
    registration_request = _request.url.path.endswith(("/auth/register/start", "/auth/identity/admin"))
    return JSONResponse(
        status_code=422,
        content={
            "detail": jsonable_encoder(
                sanitize_validation_errors(exc.errors(), redact_all_inputs=registration_request)
            )
        },
    )


app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origin_list, allow_credentials=True,
                   allow_methods=["GET","POST","PUT","DELETE","OPTIONS"], allow_headers=["Authorization","Content-Type"])
for router in [auth_router,routes_router,cargo_router,matching_router,shipments_router,fleet_router,admin_router,integrations_router,billing_router,documents_router,driver_verification_router,workflows_router,delivery_proofs_router,enforcement_router]:
    app.include_router(router, prefix="/api")

@app.get("/health", tags=["health"])
async def health():
    return {"status":"ok","service":"optifreight-api","version":"1.0.0"}

@app.get("/health/ready", tags=["health"])
async def readiness():
    from sqlalchemy import text
    from app.db import get_engine
    async with get_engine().connect() as connection:
        await connection.execute(text("SELECT 1"))
    return {"status":"ready","database":"connected"}
