import secrets

from fastapi import HTTPException, Security, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import get_settings

bearer = HTTPBearer(auto_error=False)


def require_service_token(credentials: HTTPAuthorizationCredentials | None = Security(bearer)) -> None:
    if credentials is None or not secrets.compare_digest(credentials.credentials, get_settings().service_token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"codigo": "NO_AUTENTICADO", "mensaje": "Credencial Bearer invalida o ausente."},
        )
