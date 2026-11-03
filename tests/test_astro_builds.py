import hashlib
import shutil
import uuid
from pathlib import Path

import rfc8785
import pytest

from app.builder import AstroBuilder, BuildError
from app.config import Settings
from app.models import Generacion
from app.schemas import EstadoConstruccion
from app.worker import GenerationWorker


ASTRO_PROJECT = Path(__file__).parent.parent / "astro"


def blog_snapshot() -> dict[str, object]:
    return {
        "sitio": {"nombre": "BlogDev", "slug": "blogdev"},
        "plantilla": {"nombre": "Estándar", "estructura": {"secciones": ["titulo", "contenido"], "tema": {"color_principal": "#A86F7A", "ancho_contenido_px": 760}}},
        "publicaciones": [
            {
                "titulo": "FastAPI y pruebas",
                "slug": "fastapi-y-pruebas",
                "contenido": "<p>Contenido publico <strong>verificado</strong>.</p>",
                "categoria": {"nombre": "Python", "slug": "python", "descripcion": ""},
            }
        ],
        "borrador_privado": {"titulo": "No debe aparecer"},
    }


def landing_snapshot() -> dict[str, object]:
    return {
        "sitio": {"nombre": "Landing Profesional", "slug": "landing-profesional"},
        "plantilla": {"nombre": "Estándar", "estructura": {"secciones": ["titulo", "contenido"], "tema": {"color_principal": "#A86F7A", "ancho_contenido_px": 760}}},
        "publicaciones": [],
    }


def build(snapshot: dict[str, object], site_type: str):
    return AstroBuilder(ASTRO_PROJECT, "npm run build").build(snapshot, {"tipo": site_type})


def test_real_astro_build_generates_blog_index_and_post_page():
    workspace, checksum = build(blog_snapshot(), "blogdev")
    try:
        output = workspace / "dist"
        index = (output / "index.html").read_text(encoding="utf-8")
        post = (output / "fastapi-y-pruebas" / "index.html").read_text(encoding="utf-8")
        assert checksum
        assert "BlogDev" in index
        assert "FastAPI y pruebas" in index
        assert 'href="/fastapi-y-pruebas/"' in index
        assert "No debe aparecer" not in index
        assert "Contenido publico" in post
        assert "snapshot.json" not in {path.name for path in output.rglob("*")}
    finally:
        shutil.rmtree(workspace, ignore_errors=True)


def test_real_astro_build_generates_distinct_landing_without_invented_sections():
    workspace, checksum = build(landing_snapshot(), "landing")
    try:
        output = workspace / "dist"
        index = (output / "index.html").read_text(encoding="utf-8")
        assert checksum
        assert "Landing Profesional" in index
        assert "Portafolio profesional" in index
        assert not (output / "fastapi-y-pruebas" / "index.html").exists()
        assert "Publicaciones" not in index
    finally:
        shutil.rmtree(workspace, ignore_errors=True)


def test_real_astro_build_rejects_html_outside_api1_public_allowlist():
    snapshot = blog_snapshot()
    snapshot["publicaciones"][0]["contenido"] = "<script>alert('x')</script>"
    with pytest.raises(BuildError):
        build(snapshot, "blogdev")


@pytest.mark.parametrize("content", [
    '<a href="java&#x73;cript:alert(1)">enlace</a>',
    '<a href="java&Tab;script:alert(1)">enlace</a>',
    '<a href="javascript&#58;alert(1)">enlace</a>',
    '<a href="data:text/html;base64,PHNjcmlwdD4=">enlace</a>',
    '<a src="javascript:alert(1)">enlace</a>',
])
def test_real_astro_build_rejects_obfuscated_or_disallowed_url_protocols(content):
    snapshot = blog_snapshot()
    snapshot["publicaciones"][0]["contenido"] = content
    with pytest.raises(BuildError):
        build(snapshot, "blogdev")


def test_real_astro_build_preserves_http_https_and_relative_links():
    snapshot = blog_snapshot()
    snapshot["publicaciones"][0]["contenido"] = (
        '<a href="https://example.test/docs">HTTPS</a> '
        '<a href="http://example.test/docs">HTTP</a> '
        '<a href="/interno">Raiz</a> '
        '<a href="../relativo">Relativo</a> '
        '<a href="#seccion">Fragmento</a>'
    )
    workspace, _ = build(snapshot, "blogdev")
    try:
        post = (workspace / "dist" / "fastapi-y-pruebas" / "index.html").read_text(encoding="utf-8")
        assert 'href="https://example.test/docs"' in post
        assert 'href="http://example.test/docs"' in post
        assert 'href="/interno"' in post
        assert 'href="../relativo"' in post
        assert 'href="#seccion"' in post
    finally:
        shutil.rmtree(workspace, ignore_errors=True)


class FakeApi1:
    def __init__(self, snapshot: dict[str, object]):
        self.snapshot = snapshot
        self.callbacks: list[tuple[uuid.UUID, dict[str, object]]] = []

    def export_snapshot(self, sitio_id, revision_sitio):
        return self.snapshot

    def report_generation(self, solicitud_id, payload):
        self.callbacks.append((solicitud_id, payload))


def test_worker_uses_real_astro_output_and_preserves_callback_contract(session_factory, tmp_path):
    sitio_id = uuid.uuid4()
    solicitud_id = uuid.uuid4()
    public_snapshot = blog_snapshot()
    api1 = FakeApi1(
        {
            "snapshot_publico": public_snapshot,
            "checksum_snapshot": hashlib.sha256(rfc8785.dumps(public_snapshot)).hexdigest(),
        }
    )
    settings = Settings(
        database_url="sqlite://",
        service_token="x" * 32,
        api1_base_url="https://api1.test",
        api1_service_token="y" * 32,
        artifact_storage_path=tmp_path,
        astro_project_path=ASTRO_PROJECT,
        site_configs={str(sitio_id): {"tipo": "blogdev"}},
    )
    with session_factory() as session:
        session.add(
            Generacion(
                solicitud_id=solicitud_id,
                sitio_id=sitio_id,
                revision_sitio=1,
                estado=EstadoConstruccion.PENDIENTE,
                huella_peticion="a" * 64,
            )
        )
        session.commit()
        assert GenerationWorker(settings, api1).run_once(session)
        generation = session.get(Generacion, solicitud_id)
        artifact_index = tmp_path / generation.checksum_artefacto / "index.html"
        assert generation.estado == EstadoConstruccion.GENERADA
        assert artifact_index.is_file()
        assert "FastAPI y pruebas" in artifact_index.read_text(encoding="utf-8")
        assert api1.callbacks[0][1]["sitio_id"] == str(sitio_id)
        assert api1.callbacks[0][1]["revision_sitio"] == 1
