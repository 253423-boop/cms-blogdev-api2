import hashlib
import json
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import rfc8785
import httpx
import pytest

from app.api1 import Api1Client, Api1Error
from app.builder import BuildError
from app.config import Settings
from app.models import Generacion
from app.schemas import EstadoConstruccion
from app.worker import GenerationWorker


class FakeApi1:
    def __init__(self, snapshot):
        self.snapshot = snapshot
        self.callbacks = []

    def export_snapshot(self, sitio_id, revision_sitio):
        return self.snapshot

    def report_generation(self, solicitud_id, payload):
        self.callbacks.append((solicitud_id, payload))


class FakeAstro:
    def build(self, snapshot, site_config):
        from tempfile import mkdtemp

        workspace = Path(mkdtemp())
        output = workspace / "dist"
        output.mkdir()
        (output / "index.html").write_text("<html></html>", encoding="utf-8")
        from app.builder import artifact_checksum

        return workspace, artifact_checksum(output)


class ExplodingAstro:
    def build(self, snapshot, site_config):
        raise BuildError("x" * 2000)


def test_api1_client_uses_bearer_and_validates_snapshot_checksum():
    sitio_id = uuid.uuid4()
    snapshot = {"uncontracted": ["kept opaque"]}
    checksum = hashlib.sha256(rfc8785.dumps(snapshot)).hexdigest()
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json={"snapshot_publico": snapshot, "checksum_snapshot": checksum})

    client = Api1Client("https://api1.test", "secret", httpx.Client(transport=httpx.MockTransport(handler), base_url="https://api1.test"))
    assert client.export_snapshot(sitio_id, 8)["snapshot_publico"] == snapshot
    assert seen[0].url.path == f"/sitios/{sitio_id}/revisiones/8/exportacion"
    assert seen[0].headers["authorization"] == "Bearer secret"
    client.report_generation(uuid.UUID("00000000-0000-0000-0000-000000000001"), {"estado": "FALLIDA", "ultimo_error": "simulado"})
    assert seen[1].url.path == "/interno/construcciones/00000000-0000-0000-0000-000000000001/resultado"
    assert json.loads(seen[1].content) == {"estado": "FALLIDA", "ultimo_error": "simulado"}


def test_api1_client_does_not_depend_on_remote_error_body_format():
    def handler(request):
        return httpx.Response(422, content=b"not-json", request=request)

    client = Api1Client(
        "https://api1.test",
        "secret",
        httpx.Client(transport=httpx.MockTransport(handler), base_url="https://api1.test"),
    )

    with pytest.raises(Api1Error, match="422"):
        client.export_snapshot(uuid.uuid4(), 1)


def test_worker_exports_verified_snapshot_persists_immutable_artifact_and_callbacks(session_factory, tmp_path):
    sitio_id = uuid.uuid4()
    solicitud_id = uuid.uuid4()
    public_snapshot = {"contract": "opaque"}
    snapshot = {
        "snapshot_publico": public_snapshot,
        "checksum_snapshot": hashlib.sha256(rfc8785.dumps(public_snapshot)).hexdigest(),
    }
    settings = Settings(
        database_url="sqlite://", service_token="x" * 32, api1_base_url="https://api1.test",
        api1_service_token="y" * 32, artifact_storage_path=tmp_path,
        site_configs={str(sitio_id): {"tipo": "blogdev"}}, worker_id="test-worker",
    )
    api1 = FakeApi1(snapshot)
    with session_factory() as session:
        session.add(Generacion(solicitud_id=solicitud_id, sitio_id=sitio_id, revision_sitio=2,
                               estado=EstadoConstruccion.PENDIENTE, huella_peticion="a" * 64))
        session.commit()
        assert GenerationWorker(settings, api1, FakeAstro()).run_once(session)
        result = session.get(Generacion, solicitud_id)
        assert result.estado == EstadoConstruccion.GENERADA
        assert result.callback_confirmado is True
        assert (tmp_path / result.checksum_artefacto / "index.html").is_file()
        assert api1.callbacks == [(solicitud_id, {
            "sitio_id": str(sitio_id), "revision_sitio": 2, "estado": "GENERADA", "artefacto_id": result.artefacto_id,
            "checksum_artefacto": result.checksum_artefacto, "ultimo_error": None,
        })]


def test_worker_recovers_expired_lease_without_duplicate_build(session_factory, tmp_path):
    sitio_id = uuid.uuid4()
    solicitud_id = uuid.uuid4()
    snapshot_data = {"snapshot_publico": {}, "checksum_snapshot": hashlib.sha256(rfc8785.dumps({})).hexdigest()}
    settings = Settings(database_url="sqlite://", service_token="x" * 32, api1_base_url="https://api1.test",
                        api1_service_token="y" * 32, artifact_storage_path=tmp_path,
                        site_configs={str(sitio_id): {"tipo": "landing"}})
    api1 = FakeApi1(snapshot_data)
    with session_factory() as session:
        session.add(Generacion(solicitud_id=solicitud_id, sitio_id=sitio_id, revision_sitio=1,
                               estado=EstadoConstruccion.EN_PROCESO, huella_peticion="b" * 64,
                               reclamante_id="dead", reclamada_hasta=datetime.now(timezone.utc) - timedelta(seconds=1),
                               fencing_token=4))
        session.commit()
        assert GenerationWorker(settings, api1, FakeAstro()).run_once(session)
        result = session.get(Generacion, solicitud_id)
        assert result.fencing_token == 5
        assert result.estado == EstadoConstruccion.GENERADA


def test_generation_failure_callback_keeps_correlation_and_limits_error(session_factory, tmp_path):
    sitio_id = uuid.uuid4()
    solicitud_id = uuid.uuid4()
    settings = Settings(database_url="sqlite://", service_token="x" * 32, api1_base_url="https://api1.test",
                        api1_service_token="y" * 32, artifact_storage_path=tmp_path,
                        site_configs={str(sitio_id): {"tipo": "blogdev"}})
    api1 = FakeApi1({"snapshot_publico": {}, "checksum_snapshot": "invalid"})
    with session_factory() as session:
        session.add(Generacion(solicitud_id=solicitud_id, sitio_id=sitio_id, revision_sitio=4,
                               estado=EstadoConstruccion.PENDIENTE, huella_peticion="c" * 64))
        session.commit()
        assert GenerationWorker(settings, api1, ExplodingAstro()).run_once(session)
        result = session.get(Generacion, solicitud_id)
        assert result.estado == EstadoConstruccion.FALLIDA
        assert len(result.ultimo_error) == 1000
        assert result.detalle_error == "x" * 2000
        assert api1.callbacks[0][1] == {
            "sitio_id": str(sitio_id), "revision_sitio": 4, "estado": "FALLIDA", "artefacto_id": None,
            "checksum_artefacto": None, "ultimo_error": result.ultimo_error,
        }


def test_generation_callback_rejection_does_not_confirm_delivery(session_factory, tmp_path):
    class RejectingApi1(FakeApi1):
        def report_generation(self, solicitud_id, payload):
            raise RuntimeError("API 1 rechazo el callback")

    sitio_id = uuid.uuid4()
    solicitud_id = uuid.uuid4()
    settings = Settings(database_url="sqlite://", service_token="x" * 32, api1_base_url="https://api1.test",
                        api1_service_token="y" * 32, artifact_storage_path=tmp_path,
                        site_configs={str(sitio_id): {"tipo": "blogdev"}})
    snapshot = {"snapshot_publico": {}, "checksum_snapshot": hashlib.sha256(rfc8785.dumps({})).hexdigest()}
    with session_factory() as session:
        session.add(Generacion(solicitud_id=solicitud_id, sitio_id=sitio_id, revision_sitio=1,
                               estado=EstadoConstruccion.PENDIENTE, huella_peticion="d" * 64))
        session.commit()
        with pytest.raises(RuntimeError, match="rechazo"):
            GenerationWorker(settings, RejectingApi1(snapshot), FakeAstro()).run_once(session)
        assert session.get(Generacion, solicitud_id).callback_confirmado is False
