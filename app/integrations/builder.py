import hashlib
import json
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Any


class BuildError(RuntimeError):
    pass


def artifact_checksum(root: Path) -> str:
    digest = hashlib.sha256()
    for file_path in sorted(path for path in root.rglob("*") if path.is_file()):
        relative = file_path.relative_to(root).as_posix().encode("utf-8")
        digest.update(len(relative).to_bytes(8, "big"))
        digest.update(relative)
        content = file_path.read_bytes()
        digest.update(len(content).to_bytes(8, "big"))
        digest.update(content)
    return digest.hexdigest()


class AstroBuilder:
    def __init__(self, project_path: Path, command: str):
        self.project_path = project_path
        self.command = command

    def build(self, snapshot: dict[str, Any], site_config: dict[str, str]) -> tuple[Path, str]:
        site_type = site_config.get("tipo")
        if site_type not in {"blogdev", "landing"}:
            raise BuildError("La configuración estática del sitio debe declarar tipo blogdev o landing.")
        if not self.project_path.is_dir():
            raise BuildError("No existe el proyecto Astro configurado.")
        workspace = Path(tempfile.mkdtemp(prefix="api2-astro-"))
        source = workspace / "snapshot.json"
        output = workspace / "dist"
        source.write_text(json.dumps(snapshot, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
        environment = {
            "API2_SNAPSHOT_PATH": str(source),
            "API2_OUTPUT_PATH": str(output),
            "API2_SITE_TYPE": site_type,
        }
        try:
            result = subprocess.run(
                self.command,
                cwd=self.project_path,
                shell=True,
                env={**__import__("os").environ, **environment},
                capture_output=True,
                text=True,
                timeout=300,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            shutil.rmtree(workspace, ignore_errors=True)
            raise BuildError("No se pudo ejecutar Astro.") from exc
        if result.returncode or not output.is_dir() or not any(output.rglob("*")):
            shutil.rmtree(workspace, ignore_errors=True)
            detail = (result.stderr or result.stdout).strip()
            raise BuildError(f"Astro no produjo un artefacto estático válido: {detail[:1000]}")
        return workspace, artifact_checksum(output)


def persist_artifact(storage_root: Path, workspace: Path, checksum: str) -> Path:
    output = workspace / "dist"
    storage_root.mkdir(parents=True, exist_ok=True)
    target = storage_root / checksum
    if target.exists():
        if artifact_checksum(target) != checksum:
            raise BuildError("El almacenamiento contiene un artefacto inmutable inválido.")
        shutil.rmtree(workspace, ignore_errors=True)
        return target
    shutil.move(str(output), str(target))
    shutil.rmtree(workspace, ignore_errors=True)
    return target
