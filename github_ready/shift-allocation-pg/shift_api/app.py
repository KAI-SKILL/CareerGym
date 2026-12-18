from contextlib import asynccontextmanager
from fastapi import FastAPI, Header
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
import psycopg
from .db import connect, EnvironmentBlocked
from .models import CreateAssignment, ChangeState
from . import service

@asynccontextmanager
async def lifespan(app):
    # Missing PG/schema is a startup failure, never an in-memory substitute.
    with connect() as connection:
        connection.execute('SELECT count(*) FROM principals')
    yield

app = FastAPI(title='Shift Allocation — local PostgreSQL teaching API', lifespan=lifespan)

@app.exception_handler(EnvironmentBlocked)
async def environment_error(request, exc):
    return JSONResponse(status_code=503, content={'detail':'PostgreSQL environment unavailable'})

@app.exception_handler(psycopg.Error)
async def database_error(request, exc):
    if isinstance(exc, (psycopg.errors.LockNotAvailable, psycopg.errors.QueryCanceled)):
        return JSONResponse(status_code=503, content={'detail':'database wait limit reached; retry the same event'})
    return JSONResponse(status_code=503, content={'detail':'database operation failed; no partial result committed'})

@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    return JSONResponse(status_code=422, content={'detail':'request validation failed',
        'fields':[list(e['loc']) for e in exc.errors()]})

@app.get('/health')
def health():
    with connect() as connection:
        connection.execute('SELECT 1')
    return {'status':'ok','database':'PostgreSQL17'}

@app.post('/assignments', status_code=201)
def create_assignment(body: CreateAssignment, authorization: str | None = Header(default=None)):
    return service.create(authorization, body)

@app.get('/assignments/{assignment_id}')
def read_assignment(assignment_id: str, authorization: str | None = Header(default=None)):
    return service.read(authorization, assignment_id)

@app.post('/assignments/{assignment_id}/cancel')
def cancel(assignment_id: str, body: ChangeState, authorization: str | None = Header(default=None)):
    return service.change(authorization,assignment_id,'cancel',body)

@app.post('/assignments/{assignment_id}/restore')
def restore(assignment_id: str, body: ChangeState, authorization: str | None = Header(default=None)):
    return service.change(authorization,assignment_id,'restore',body)
