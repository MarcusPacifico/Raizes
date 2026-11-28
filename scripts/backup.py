"""Cria cópias do banco e mantém as mais recentes para recuperação."""

import argparse
from datetime import datetime, timezone
import logging
import os
from pathlib import Path
import re
import subprocess
import time
from uuid import uuid4


def criar_copia(pasta_copias, quantidade_mantida):
    if quantidade_mantida < 1:
        raise ValueError("Mantenha pelo menos uma cópia do banco.")
    pasta_copias = Path(pasta_copias)
    pasta_copias.mkdir(parents=True, exist_ok=True)
    horario_copia = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    nome_copia = f"raizes_{horario_copia}_{uuid4().hex[:8]}.dump"
    arquivo_copia = pasta_copias / nome_copia
    copia_em_gravacao = arquivo_copia.with_suffix(".partial")
    try:
        subprocess.run(
            [
                os.environ.get("PG_DUMP_BIN", "pg_dump"),
                "--format=custom",
                "--no-owner",
                "--no-acl",
                "--no-password",
                "--file", str(copia_em_gravacao),
            ],
            check=True,
            capture_output=True,
            timeout=300,
        )
        if copia_em_gravacao.stat().st_size == 0:
            raise RuntimeError("O arquivo de backup ficou vazio.")
        copia_em_gravacao.chmod(0o600)
        # Só considero a cópia pronta depois que o pg_dump termina sem erro.
        copia_em_gravacao.replace(arquivo_copia)
    finally:
        copia_em_gravacao.unlink(missing_ok=True)

    copias_concluidas = sorted(
        (
            caminho for caminho in pasta_copias.iterdir()
            if re.fullmatch(r"raizes_\d{8}T\d{12}Z_[0-9a-f]{8}\.dump", caminho.name)
            and caminho.is_file() and not caminho.is_symlink()
        ),
        key=lambda caminho: caminho.name,
        reverse=True,
    )
    # Só removo cópias desta rotina, depois de concluir a nova.
    for copia_antiga in copias_concluidas[quantidade_mantida:]:
        copia_antiga.unlink(missing_ok=True)
    logging.info("Backup concluído: %s", arquivo_copia.name)
    return arquivo_copia


def main():
    argumentos_backup = argparse.ArgumentParser()
    argumentos_backup.add_argument("--uma-vez", action="store_true")
    opcoes_backup = argumentos_backup.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    pasta_copias = os.environ.get("BACKUP_DIR", "/backups")
    intervalo_copias = int(os.environ.get("BACKUP_INTERVAL_SECONDS", "86400"))
    quantidade_mantida = int(os.environ.get("BACKUP_KEEP", "7"))
    if intervalo_copias < 1 or quantidade_mantida < 1:
        raise SystemExit("Intervalo e quantidade de cópias precisam ser positivos.")
    while True:
        try:
            criar_copia(pasta_copias, quantidade_mantida)
        except (OSError, subprocess.SubprocessError, RuntimeError):
            # Não exponho a saída do processo, que pode conter dados da conexão.
            logging.error("Backup não concluído. Confira o banco e a pasta de cópias.")
            if opcoes_backup.uma_vez:
                return 1
            time.sleep(min(intervalo_copias, 300))
            continue
        if opcoes_backup.uma_vez:
            return 0
        time.sleep(intervalo_copias)


if __name__ == "__main__":
    raise SystemExit(main())
