from fastapi import HTTPException

from app.services.request_errors import RequestServiceError


def to_http_error(error: RequestServiceError) -> HTTPException:
    return HTTPException(
        status_code=error.status_code,
        detail={"codigo": error.codigo, "mensaje": error.mensaje},
    )
