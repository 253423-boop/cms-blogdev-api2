import uuid

import pytest
from fastapi import HTTPException, Response
from sqlalchemy.exc import IntegrityError

from app.config import get_settings
from app.main import create_generacion
from app.models import Artefacto, Generacion
from app.schemas import EstadoConstruccion, GeneracionEntrada


def generation_payload(**overrides):
    payload = {
        "solicitud_id": str(uuid.uuid4()),
        "sitio_id": str(uuid.uuid4()),
        "revision_sitio": 5,
    }
    payload.update(overrides)
    return payload


def test_protected_endpoints_return_401(client):
    response = client.post("/generaciones", json=generation_payload())
    assert response.status_code == 401
    assert response.json()["detail"]["codigo"] == "NO_AUTENTICADO"


def test_generation_is_accepted_retrievable_and_idempotent(client, auth_headers):
    payload = generation_payload()
    correlation = str(uuid.uuid4())

    created = client.post("/generaciones", json=payload, headers={**auth_headers, "X-Correlation-ID": correlation})
    assert created.status_code == 202
    assert created.json()["estado"] == "PENDIENTE"
    assert created.headers["X-Correlation-ID"] == correlation

    repeated = client.post("/generaciones", json=payload, headers=auth_headers)
    assert repeated.status_code == 200
    assert repeated.json() == created.json()

    retrieved = client.get(f"/generaciones/{payload['solicitud_id']}", headers=auth_headers)
    assert retrieved.status_code == 200
    assert retrieved.json() == created.json()


def test_generation_idempotency_conflict_returns_409(client, auth_headers):
    payload = generation_payload()
    assert client.post("/generaciones", json=payload, headers=auth_headers).status_code == 202
    payload["revision_sitio"] = 6

    response = client.post("/generaciones", json=payload, headers=auth_headers)
    assert response.status_code == 409
    assert response.json()["detail"]["codigo"] == "IDEMPOTENCIA_EN_CONFLICTO"


def test_generation_persistence_failure_is_not_reported_as_idempotency_conflict(session_factory, monkeypatch):
    payload = GeneracionEntrada.model_validate(generation_payload())
    session = session_factory()

    def failed_commit():
        raise IntegrityError("INSERT", {}, Exception("not-null constraint"))

    monkeypatch.setattr(session, "commit", failed_commit)
    try:
        with pytest.raises(HTTPException) as raised:
            create_generacion(payload, Response(), session)
        assert raised.value.status_code == 500
        assert raised.value.detail["codigo"] == "PERSISTENCIA_FALLIDA"
    finally:
        session.close()


def test_deployment_correlates_with_generation(client, auth_headers, session_factory):
    generation = generation_payload()
    assert client.post("/generaciones", json=generation, headers=auth_headers).status_code == 202
    artifact_id = str(uuid.uuid4())
    with session_factory() as session:
        row = session.get(Generacion, uuid.UUID(generation["solicitud_id"]))
        row.estado = EstadoConstruccion.GENERADA
        row.artefacto_id = artifact_id
        session.add(Artefacto(artefacto_id=artifact_id, checksum_artefacto="c" * 64,
                             ruta_relativa="bundle", tipo_contenido="text/html",
                             sitio_id=row.sitio_id, revision_sitio=row.revision_sitio))
        session.commit()
    deployment = {
        "orden_id": str(uuid.uuid4()),
        "solicitud_id": generation["solicitud_id"],
        "sitio_id": generation["sitio_id"],
        "revision_sitio": generation["revision_sitio"],
        "artefacto_id": artifact_id,
    }
    created = client.post("/despliegues", json=deployment, headers=auth_headers)
    assert created.status_code == 202
    assert created.json()["estado"] == "PENDIENTE"
    assert client.post("/despliegues", json=deployment, headers=auth_headers).status_code == 200
    reconciled = client.get(f"/despliegues/{deployment['orden_id']}", headers=auth_headers)
    assert reconciled.status_code == 200
    assert reconciled.json() == {
        "orden_id": deployment["orden_id"], "solicitud_id": deployment["solicitud_id"],
        "sitio_id": deployment["sitio_id"], "revision_sitio": deployment["revision_sitio"],
        "artefacto_id": artifact_id, "estado": "PENDIENTE", "despliegue_externo_id": None,
        "estado_vercel": None, "destino_activado": None, "ultimo_error": None,
    }

    deployment["sitio_id"] = str(uuid.uuid4())
    conflict = client.post("/despliegues", json=deployment, headers=auth_headers)
    assert conflict.status_code == 409
    assert conflict.json()["detail"]["codigo"] == "IDEMPOTENCIA_EN_CONFLICTO"


def test_unknown_resources_return_404(client, auth_headers):
    assert client.get(f"/generaciones/{uuid.uuid4()}", headers=auth_headers).status_code == 404
    assert client.get(f"/despliegues/{uuid.uuid4()}", headers=auth_headers).status_code == 404
    assert client.get(f"/artefactos/{uuid.uuid4()}/index.html", headers=auth_headers).status_code == 404


def test_artifact_is_private(client, auth_headers, session_factory, tmp_path):
    settings = get_settings()
    original_storage = settings.artifact_storage_path
    settings.artifact_storage_path = tmp_path
    artifact_id = "artifact:preview_01"
    (tmp_path / "bundle").mkdir()
    (tmp_path / "bundle" / "index.html").write_text("<h1>private</h1>", encoding="utf-8")
    with session_factory() as session:
        session.add(
            Artefacto(
                artefacto_id=artifact_id,
                checksum_artefacto="a" * 64,
                ruta_relativa="bundle",
                tipo_contenido="text/html",
                sitio_id=uuid.uuid4(),
                revision_sitio=1,
            )
        )
        session.commit()

    try:
        assert client.get(f"/artefactos/{artifact_id}/index.html", headers=auth_headers).status_code == 200
    finally:
        settings.artifact_storage_path = original_storage


def test_artifact_ids_are_opaque_but_reject_paths(client, auth_headers, session_factory, tmp_path):
    settings = get_settings()
    original_storage = settings.artifact_storage_path
    settings.artifact_storage_path = tmp_path
    artifact_id = "opaque:artifact_01"
    (tmp_path / "bundle").mkdir()
    (tmp_path / "bundle" / "index.html").write_text("private", encoding="utf-8")
    with session_factory() as session:
        session.add(Artefacto(artefacto_id=artifact_id, checksum_artefacto="b" * 64,
                             ruta_relativa="bundle", tipo_contenido="text/html",
                             sitio_id=uuid.uuid4(), revision_sitio=1))
        session.commit()
    try:
        assert client.get(f"/artefactos/{artifact_id}/index.html", headers=auth_headers).status_code == 200
        assert client.get("/artefactos/..%2Fsecret/index.html", headers=auth_headers).status_code == 404
    finally:
        settings.artifact_storage_path = original_storage
