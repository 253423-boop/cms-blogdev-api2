import argparse
import logging

from app.db import get_session_factory
from app.services.generation_worker import GenerationWorker

logger = logging.getLogger(__name__)


def main() -> None:
    worker = GenerationWorker()
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true", help="Procesa una sola orden y termina.")
    args = parser.parse_args()
    if args.once:
        with get_session_factory()() as session:
            worker.run_once(session)
    else:
        try:
            worker.run_forever()
        except KeyboardInterrupt:
            logger.info("Worker de generación detenido.")


if __name__ == "__main__":
    main()
