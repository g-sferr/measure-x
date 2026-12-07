FROM python:3.11-slim

WORKDIR /app

# Compilatore necessario per estensioni C (es. netifaces)
RUN apt-get update && apt-get install -y --no-install-recommends gcc libc6-dev \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt /tmp/requirements.txt
COPY exporter/requirements.txt /tmp/exporter-requirements.txt

RUN pip install --no-cache-dir -r /tmp/requirements.txt \
    && pip install --no-cache-dir -r /tmp/exporter-requirements.txt

COPY . /app

CMD ["python3", "-u", "coordinator.py"]
