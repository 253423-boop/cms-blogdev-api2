import uuid
from datetime import datetime, timedelta, timezone

import httpx

from app.config import Settings
from app.deployment_worker import DeploymentWorker
from app.models import Artefacto, Despliegue, Generacion
from app.schemas import EstadoConstruccion, EstadoDespliegue
from app.vercel import AmbiguousDeploymentError, VercelDeployment, VercelHttpAdapter


class FakeApi1:
    def __init__(self, deployment):
        self.deployment = deployment
        self.callbacks = []

    def deployment_authorization(self, orden_id):
        return {"orden_id": str(orden_id), "sitio_id": str(self.deployment.sitio_id),
                "revision_sitio": self.deployment.revision_sitio,
                "artefacto_id": str(self.deployment.artefacto_id), "autorizado": True}

    def report_deployment(self, orden_id, payload):
        self.callbacks.append((orden_id, payload))


class FakeVercel:
    def __init__(self, create_result=None, reconcile_result=None, ambiguous=False):
        self.create_result = create_result
        self.reconcile_result = reconcile_result
        self.ambiguous = ambiguous
        self.creates = 0
        self.reconciles = 0

    def create_deployment(self, artifact_root):
        self.creates += 1
        assert (artifact_root / "index.html").is_file()
        if self.ambiguous:
            raise AmbiguousDeploymentError("timeout simulado")
        return self.create_result

    def get_deployment(self, deployment_id):
        self.reconciles += 1
        return self.reconcile_result


def add_pending_deployment(session, tmp_path):
    sitio_id, solicitud_id, orden_id = (uuid.uuid4() for _ in range(3))
    artifact_id = "artifact:opaque_01"
    checksum = "d" * 64
    (tmp_path / checksum).mkdir()
    (tmp_path / checksum / "index.html").write_text("ok", encoding="utf-8")
    session.add(Generacion(solicitud_id=solicitud_id, sitio_id=sitio_id, revision_sitio=3,
                           estado=EstadoConstruccion.GENERADA, artefacto_id=artifact_id,
                           checksum_artefacto=checksum, huella_peticion="e" * 64))
    session.add(Artefacto(artefacto_id=artifact_id, checksum_artefacto=checksum, ruta_relativa=checksum,
                          tipo_contenido="text/html", sitio_id=sitio_id, revision_sitio=3))
    deployment = Despliegue(orden_id=orden_id, solicitud_id=solicitud_id, sitio_id=sitio_id, revision_sitio=3,
                            artefacto_id=artifact_id, estado=EstadoDespliegue.PENDIENTE, huella_peticion="f" * 64)
    session.add(deployment)
    session.commit()
    return deployment


def settings(tmp_path, sitio_id):
    return Settings(database_url="sqlite://", service_token="x" * 32, api1_base_url="https://api1.test",
                    api1_service_token="y" * 32, artifact_storage_path=tmp_path, lease_seconds=10,
                    vercel_token="token", site_configs={str(sitio_id): {"tipo": "blogdev", "vercel_project_id": "project-1", "vercel_target_url": "https://site.example"}})


def test_deployment_requires_current_authorization_and_reports_ready(session_factory, tmp_path):
    with session_factory() as session:
        deployment = add_pending_deployment(session, tmp_path)
        api1 = FakeApi1(deployment)
        vercel = FakeVercel(create_result=VercelDeployment("vercel-1", "READY", "https://site.example", "project-1", ("https://site.example",)))
        assert DeploymentWorker(settings(tmp_path, deployment.sitio_id), api1, vercel).run_once(session)
        result = session.get(Despliegue, deployment.orden_id)
        assert result.estado == EstadoDespliegue.DESPLEGADA
        assert result.despliegue_externo_id == "vercel-1"
        assert api1.callbacks == [(deployment.orden_id, {
            "solicitud_id": str(deployment.solicitud_id), "sitio_id": str(deployment.sitio_id),
            "revision_sitio": 3, "artefacto_id": "artifact:opaque_01", "estado": "DESPLEGADA",
            "despliegue_externo_id": "vercel-1", "estado_vercel": "READY", "destino_activado": "https://site.example",
            "ultimo_error": None,
        })]
        assert result.estado_vercel == "READY"
        assert result.destino_activado == "https://site.example"


def test_pending_vercel_deployment_is_reconciled_without_second_post(session_factory, tmp_path):
    with session_factory() as session:
        deployment = add_pending_deployment(session, tmp_path)
        api1 = FakeApi1(deployment)
        vercel = FakeVercel(create_result=VercelDeployment("vercel-2", "BUILDING"),
                            reconcile_result=VercelDeployment("vercel-2", "READY", "https://site.example"))
        vercel.create_result = VercelDeployment("vercel-2", "BUILDING", project_id="project-1")
        vercel.reconcile_result = VercelDeployment("vercel-2", "READY", "https://site.example", "project-1", ("https://site.example",))
        worker = DeploymentWorker(settings(tmp_path, deployment.sitio_id), api1, vercel)
        assert worker.run_once(session)
        result = session.get(Despliegue, deployment.orden_id)
        result.reclamada_hasta = datetime.now(timezone.utc) - timedelta(seconds=1)
        session.commit()
        assert worker.run_once(session)
        assert vercel.creates == 1
        assert vercel.reconciles == 1
        assert session.get(Despliegue, deployment.orden_id).estado == EstadoDespliegue.DESPLEGADA


def test_ambiguous_post_remains_in_process_and_is_not_repeated(session_factory, tmp_path):
    with session_factory() as session:
        deployment = add_pending_deployment(session, tmp_path)
        api1, vercel = FakeApi1(deployment), FakeVercel(ambiguous=True)
        worker = DeploymentWorker(settings(tmp_path, deployment.sitio_id), api1, vercel)
        assert worker.run_once(session)
        result = session.get(Despliegue, deployment.orden_id)
        assert result.estado == EstadoDespliegue.EN_PROCESO
        assert result.despliegue_externo_id is None
        assert result.reclamada_hasta is None
        assert worker.run_once(session) is False
        assert vercel.creates == 1
        assert api1.callbacks == []


def test_failed_deployment_callback_keeps_correlation_and_uses_contract_error(session_factory, tmp_path):
    with session_factory() as session:
        deployment = add_pending_deployment(session, tmp_path)
        api1 = FakeApi1(deployment)
        vercel = FakeVercel(create_result=VercelDeployment("vercel-error", "ERROR"))
        assert DeploymentWorker(settings(tmp_path, deployment.sitio_id), api1, vercel).run_once(session)
        result = session.get(Despliegue, deployment.orden_id)
        assert result.estado == EstadoDespliegue.FALLIDA
        assert result.despliegue_externo_id is None
        assert len(result.ultimo_error) <= 1000
        assert api1.callbacks == [(deployment.orden_id, {
            "solicitud_id": str(deployment.solicitud_id), "sitio_id": str(deployment.sitio_id),
            "revision_sitio": 3, "artefacto_id": "artifact:opaque_01", "estado": "FALLIDA",
            "despliegue_externo_id": None, "estado_vercel": None, "destino_activado": None,
            "ultimo_error": result.ultimo_error,
        })]


def test_ready_without_configured_destination_is_not_reported_as_deployed(session_factory, tmp_path):
    with session_factory() as session:
        deployment = add_pending_deployment(session, tmp_path)
        api1 = FakeApi1(deployment)
        vercel = FakeVercel(create_result=VercelDeployment("vercel-other", "READY", "https://other.example", "project-1", ("https://other.example",)))
        assert DeploymentWorker(settings(tmp_path, deployment.sitio_id), api1, vercel).run_once(session)
        result = session.get(Despliegue, deployment.orden_id)
        assert result.estado == EstadoDespliegue.FALLIDA
        assert result.despliegue_externo_id is None
        assert api1.callbacks[0][1]["estado"] == "FALLIDA"


def test_http_vercel_adapter_requires_https_and_encodes_artifact(tmp_path):
    (tmp_path / "index.html").write_text("<h1>ok</h1>", encoding="utf-8")
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json={"id": "vercel-3", "projectId": "project", "readyState": "READY", "url": "site.example", "alias": ["site.example"]})

    adapter = VercelHttpAdapter("https://vercel.test", "token", "project", "https://site.example",
                                httpx.Client(base_url="https://vercel.test", transport=httpx.MockTransport(handler)))
    assert adapter.create_deployment(tmp_path).url == "https://site.example"
    assert seen[0].url.path == "/v13/deployments"
    assert b'"encoding":"base64"' in seen[0].content


def test_http_vercel_adapter_waits_for_async_alias_assignment(tmp_path):
    (tmp_path / "index.html").write_text("<h1>ok</h1>", encoding="utf-8")
    calls = []

    def handler(request):
        calls.append(request)
        if request.url.path == "/v13/deployments" and request.method == "POST":
            return httpx.Response(200, json={"id": "vercel-async", "projectId": "project", "readyState": "READY", "url": "hash.vercel.app", "alias": []})
        elif request.url.path == "/v13/deployments/vercel-async" and request.method == "GET":
            return httpx.Response(200, json={"id": "vercel-async", "projectId": "project", "readyState": "READY", "url": "hash.vercel.app", "alias": ["site.example"]})
        return httpx.Response(404)

    adapter = VercelHttpAdapter("https://vercel.test", "token", "project", "https://site.example",
                                httpx.Client(base_url="https://vercel.test", transport=httpx.MockTransport(handler)))
    res = adapter.create_deployment(tmp_path)
    assert "https://site.example" in res.urls
    assert len(calls) == 2

