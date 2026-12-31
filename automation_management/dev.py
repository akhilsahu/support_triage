"""Launch both web clients, one shared API, and one scheduler for local development."""
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

from .be.config import Settings

ROOT = Path(__file__).resolve().parents[1]


def main():
    settings = Settings()
    if not (settings.enabled and settings.owner_id and settings.operator_key):
        raise SystemExit(
            "Set YULLO_AUTOMATION_ENABLED, OWNER_ID and OPERATOR_KEY before starting all services."
        )
    api, web, panel = (
        int(os.getenv(name, default))
        for name, default in (("API_PORT", "8001"), ("WEB_PORT", "3000"), ("BOT_PORT", "3100"))
    )
    if len({api, web, panel}) != 3 or not all(0 < port < 65536 for port in (api, web, panel)):
        raise SystemExit("Use three distinct valid ports.")
    clients = [(ROOT / "ui", web), (ROOT / "automation_management/fe", panel)]
    for folder, _ in clients:
        if not (folder / "node_modules/.bin/vite").exists():
            raise SystemExit(f"Run npm ci in {folder}")
    processes = []

    def stop(*_):
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, stop)
    try:
        children_env = {
            k: v for k, v in os.environ.items() if not k.startswith("YULLO_AUTOMATION_")
        }
        children_env.update(
            VITE_BOT_ORIGIN=f"http://127.0.0.1:{panel}",
            VITE_BACKEND_URL=f"http://127.0.0.1:{api}", VITE_PUBLIC_ORIGIN=f"http://127.0.0.1:{web}"
        )
        for folder, port in clients:
            processes.append(
                subprocess.Popen(
                    [
                        "node_modules/.bin/vite",
                        "--host",
                        "127.0.0.1",
                        "--port",
                        str(port),
                        "--strictPort",
                    ],
                    cwd=folder,
                    env=children_env,
                )
            )
        processes.append(
            subprocess.Popen([sys.executable, "-m", "automation_management.be.worker"], cwd=ROOT)
        )
        processes.append(
            subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "app.main:app",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    str(api),
                    "--reload",
                    "--reload-dir",
                    "app",
                    "--reload-dir",
                    "automation_management/be",
                ],
                cwd=ROOT,
            )
        )
        while all(p.poll() is None for p in processes):
            time.sleep(0.5)
        raise SystemExit("A development service stopped. Shutting down the group.")
    finally:
        for process in processes:
            if process.poll() is None:
                process.terminate()
        for process in processes:
            process.wait()


if __name__ == "__main__":
    main()
