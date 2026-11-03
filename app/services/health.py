from sqlalchemy.orm import Session

from app.repository.health import check_connection
from app.services.request_errors import RequestServiceError


def health_check(session: Session) -> None:
    try:
        check_connection(session)
    except Exception as error:
        raise RequestServiceError(503, "BASE_DE_DATOS_NO_DISPONIBLE", "Base de datos no disponible.") from error
