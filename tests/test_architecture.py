from pathlib import Path

from app.services.deployment_worker import DeploymentWorker as ServiceDeploymentWorker
from app.services.generation_worker import GenerationWorker as ServiceGenerationWorker
from app.deployment_worker import DeploymentWorker
from app.worker import GenerationWorker


ROOT = Path(__file__).parents[1] / "app"


def test_primary_layers_are_explicit() -> None:
    for layer in ("controllers", "services", "repository", "models"):
        assert (ROOT / layer).is_dir()
    assert (ROOT / "models" / "__init__.py").is_file()
    assert (ROOT / "integrations").is_dir()


def test_composition_root_uses_controllers_without_orm_queries() -> None:
    source = (ROOT / "main.py").read_text(encoding="utf-8")
    assert "app.controllers" in source
    assert "sqlalchemy" not in source
    assert "app.models" not in source


def test_worker_commands_keep_their_public_classes() -> None:
    assert GenerationWorker is ServiceGenerationWorker
    assert DeploymentWorker is ServiceDeploymentWorker
