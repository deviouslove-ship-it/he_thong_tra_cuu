"""Local Windows test launcher. Give each server its own shutdown request file."""

import sys
from pathlib import Path

import uvicorn


def main(port: int, request: Path) -> None:
    async def check_stop() -> None:
        if request.is_file():
            # Let Uvicorn drain requests and run the application's lifespan cleanup.
            server.should_exit = True

    server = uvicorn.Server(
        uvicorn.Config(
            "app.main:create_app",
            factory=True,
            host="127.0.0.1",
            port=port,
            callback_notify=check_stop,
            timeout_notify=1,
        )
    )
    server.run()
    if not server.started:
        raise SystemExit(1)


if __name__ == "__main__":
    main(int(sys.argv[1]), Path(sys.argv[2]))
