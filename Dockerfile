FROM python:3.13-slim AS aplicacao

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
WORKDIR /app

COPY pyproject.toml ./
COPY app ./app
RUN pip install --no-cache-dir .

COPY alembic.ini ./
COPY migrations ./migrations
COPY scripts ./scripts

RUN useradd --create-home aluno && chown -R aluno:aluno /app
USER aluno
EXPOSE 8000
CMD ["python", "-m", "scripts.iniciar"]

# O gerador de carga executa o Locust ou o script da rajada.
FROM aplicacao AS carga
USER root
RUN pip install --no-cache-dir ".[carga]"
COPY carga/locustfile.py ./carga/locustfile.py
USER aluno
CMD ["python", "-m", "locust", "-f", "carga/locustfile.py", "--host", "http://api:8000"]

# O backup usa as ferramentas da mesma versão do banco e Python para agendar.
FROM postgres:18.6 AS backup
RUN apt-get update \
    && apt-get install -y --no-install-recommends python3 \
    && rm -rf /var/lib/apt/lists/*
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY scripts/backup.py /backup.py
ENTRYPOINT ["python3", "/backup.py"]
CMD []
