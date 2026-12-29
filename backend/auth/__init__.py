from secrets import compare_digest

from fastapi import HTTPException, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import SecretStr


def require_token(token: SecretStr):
    expected = token.get_secret_value().encode()

    async def authenticate(
        credentials: HTTPAuthorizationCredentials | None = Security(HTTPBearer(auto_error=False)),
    ) -> None:
        if credentials is None or not compare_digest(credentials.credentials.encode(), expected):
            raise HTTPException(401, headers={"WWW-Authenticate": "Bearer"})

    return authenticate
