"""Transport only: validation, HTTP status and request correlation."""
from contextlib import asynccontextmanager
from typing import Annotated, Literal
import sqlite3
from uuid import uuid4

from fastapi import FastAPI, Header, Path, Query, Request
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from .models import TicketCreate, TicketPatch
from .repository import Repository, ServiceError


TicketId = Annotated[str, Path(pattern=r"^[a-f0-9]{32}$")]


def create_app(db_path="runtime/tickets.sqlite3") -> FastAPI:
    repository = Repository(db_path)

    @asynccontextmanager
    async def lifespan(app):
        repository.initialize()
        yield

    app = FastAPI(title="Local Support Ticket API", version="0.1.0", lifespan=lifespan,
                  description="Synthetic portfolio exercise. Local single-user service; no authentication or production deployment claim.")
    app.state.repository = repository

    @app.middleware("http")
    async def request_identity(request: Request, call_next):
        request.state.request_id = uuid4().hex
        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        return response

    @app.exception_handler(ServiceError)
    async def service_error(request, error):
        return JSONResponse(status_code=error.status, content={"error": {
            "code": error.code, "message": error.message, "details": error.details}})

    @app.exception_handler(sqlite3.OperationalError)
    async def storage_error(request, error):
        return JSONResponse(status_code=503, content={"error": {
            "code": "storage_unavailable", "message": "Database operation could not complete; inspect the local service", "details": {}}})

    @app.exception_handler(ValidationError)
    async def merged_validation_error(request, error):
        # PATCH is validated a second time after merging the existing complete contract.
        return JSONResponse(status_code=422, content={"error": {
            "code": "invalid_merged_ticket", "message": "Changes do not form a valid ticket", "details": {}}})

    @app.get("/health")
    def health():
        return repository.health()

    @app.post("/tickets", status_code=201)
    def create_ticket(item: TicketCreate, request: Request,
                      idempotency_key: Annotated[str, Header(min_length=8, max_length=128, pattern=r"^[A-Za-z0-9._-]+$")]):
        result, replayed = repository.create(item, idempotency_key, request.state.request_id)
        return JSONResponse(status_code=200 if replayed else 201, content=result,
                            headers={"Idempotency-Replayed": str(replayed).lower(), "Location": "/tickets/" + result["id"]})

    @app.get("/tickets")
    def list_tickets(priority: Literal["urgent", "high", "normal"] | None = None,
                     status: Literal["open", "in_progress", "resolved"] | None = None,
                     limit: Annotated[int, Query(ge=1, le=100)] = 20,
                     offset: Annotated[int, Query(ge=0)] = 0):
        return repository.list(priority=priority, status=status, limit=limit, offset=offset)

    @app.get("/tickets/{ticket_id}")
    def get_ticket(ticket_id: TicketId):
        return repository.get(ticket_id)

    @app.patch("/tickets/{ticket_id}")
    def update_ticket(ticket_id: TicketId, patch: TicketPatch, request: Request):
        return repository.patch(ticket_id, patch, request.state.request_id)

    @app.get("/tickets/{ticket_id}/audit")
    def ticket_audit(ticket_id: TicketId):
        return repository.audit(ticket_id)

    return app
