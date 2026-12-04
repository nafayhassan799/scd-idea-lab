"""Run a Postgres-backed API with a psycopg-compatible event loop."""

import asyncio
from argparse import ArgumentParser

import uvicorn

PORTS = {"orchestrator": 8001, "profiles": 8003, "agentops": 8007}


def main() -> None:
    parser = ArgumentParser()
    parser.add_argument("service", choices=PORTS)
    args = parser.parse_args()
    config = uvicorn.Config(
        f"services.{args.service}.main:app", host="127.0.0.1", port=PORTS[args.service]
    )
    asyncio.run(uvicorn.Server(config).serve(), loop_factory=asyncio.SelectorEventLoop)


if __name__ == "__main__":
    main()
