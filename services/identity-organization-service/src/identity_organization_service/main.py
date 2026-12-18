import os
from typing import Annotated

import psycopg
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends, FastAPI, HTTPException
from fastapi.security import HTTPBasic, HTTPBasicCredentials

app = FastAPI(title="identity-organization-service", version="0.1.0")
hasher = PasswordHasher()


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "identity-organization-service"}


@app.get("/me")
def current_user(credentials: Annotated[HTTPBasicCredentials, Depends(HTTPBasic())]):
    with psycopg.connect(os.environ["DATABASE_URL"]) as db:
        user = db.execute(
            """
            SELECT id, password_hash FROM users
            WHERE lower(email) = lower(%s) AND status = 'active'
        """,
            (credentials.username,),
        ).fetchone()
    try:
        if user and hasher.verify(user[1], credentials.password):
            return {"id": user[0]}
    except (InvalidHashError, VerificationError):
        pass
    raise HTTPException(401, "Ошибка входа", headers={"WWW-Authenticate": "Basic"})
