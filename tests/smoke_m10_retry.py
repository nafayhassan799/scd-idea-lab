"""Inject one malformed completion, then exercise the real selected adapter on retry."""

import argparse
import json
import os
import time
from pathlib import Path
from secrets import token_urlsafe

from fastapi.testclient import TestClient

from jobs.scoring_model.train import check_split
from services.scoring_model.engine import Generation, LocalEngine
from services.scoring_model.main import create_app


class MalformedFirst:
    def __init__(self, engine: LocalEngine):
        self.engine = engine
        self.model_id = engine.model_id
        self.prompt_version = engine.prompt_version
        self.calls = 0

    def generate(self, messages: list[dict[str, str]], timeout: float) -> Generation:
        self.calls += 1
        if self.calls == 1:
            return Generation("{", 0, 0)
        if "last output was invalid" not in messages[0]["content"]:
            raise ValueError("Expected the production corrective instruction.")
        return self.engine.generate(messages, timeout)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--adapter", type=Path, required=True)
    parser.add_argument("--base", type=Path, default=Path(".idea-lab-data/m10/base"))
    parser.add_argument("--case", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rows = check_split(Path("data/m10/v1"), "validation")
    item = next(row for row in rows if row.example_id == args.case)
    engine = MalformedFirst(LocalEngine.load(args.adapter, args.base, "cuda"))
    token = token_urlsafe(36)
    os.environ["MODEL_HOSTED_ENABLED"] = "0"
    app = create_app(engine, token=token, local_seconds=80)
    with TestClient(app) as client:
        sample = item.task.model_copy(update={"parent_step": "p6-controlled-retry"})
        started = time.monotonic()
        response = client.post("/score", json=sample.model_dump(mode="json"),
                               headers={"Authorization": "Bearer " + token})
        response.raise_for_status()
    if engine.calls != 2 or response.headers["X-M10-Route"] != "local_tuned":
        raise ValueError("Expected exactly one corrective retry accepted from the real selected adapter.")
    result = {
        "case": item.example_id, "transport": "Production M10 HTTP handler through ASGI",
        "first_generation": "Injected malformed JSON",
        "second_generation": "Actual selected CUDA adapter with production corrective instruction",
        "retry_count": engine.calls - 1, "latency_ms": round((time.monotonic() - started) * 1000),
        "route": response.headers["X-M10-Route"], "http_status": response.status_code, "prediction": response.json(),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
