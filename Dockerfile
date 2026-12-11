FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    RADAR_ROOT=/app

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY pyproject.toml ./
COPY radar ./radar
COPY config/radar.yaml config/seeds.yaml config/taxonomy.yaml ./config/
COPY vault/Home.md ./vault/Home.md
COPY vault/Dashboards ./vault/Dashboards
COPY vault/Templates ./vault/Templates
COPY vault/.obsidian ./vault/.obsidian

RUN useradd -u 1000 -m -s /bin/sh frontier

USER 1000:1000

EXPOSE 7777

ENTRYPOINT ["python", "-m", "radar"]
CMD ["serve"]
