"""Prepara as tabelas e os dados antes de iniciar a API no contêiner."""

import os
import subprocess
import sys


def main():
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True)
    subprocess.run([sys.executable, "-m", "app.cli", "seed"], check=True)
    processos_da_api = int(os.environ.get("API_WORKERS", "4"))
    if processos_da_api < 1:
        raise SystemExit("API_WORKERS deve ser maior que zero.")
    # O Uvicorn recebe os sinais de parada enviados pelo Docker.
    os.execvp(
        "uvicorn",
        [
            "uvicorn",
            "app.main:app",
            "--host",
            "0.0.0.0",
            "--port",
            "8000",
            "--workers",
            str(processos_da_api),
        ],
    )


if __name__ == "__main__":
    main()
