"""Atualiza a cópia do contrato OpenAPI usada na documentação."""

import json
from pathlib import Path

from app.main import app


def main():
    destino = Path(__file__).resolve().parents[1] / "docs/openapi/openapi.json"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(app.openapi(), ensure_ascii=False, indent=2), encoding="utf-8")
    print("Contrato OpenAPI atualizado.")


if __name__ == "__main__":
    main()
