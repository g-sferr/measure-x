"""
measurex_exporter.py
Prometheus exporter per Measure-X.
Legge lo stato interno del coordinator via REST API e lo espone come metriche Prometheus.
"""

import os
import signal
import threading
import time
import requests
from prometheus_client import start_http_server, Gauge

# Configurazione (sovrascrivibile via variabili d'ambiente per Docker Compose)
COORDINATOR_URL = os.getenv("COORDINATOR_URL", "http://127.0.0.1:8085")
EXPORTER_PORT = int(os.getenv("EXPORTER_PORT", "9100"))
SCRAPE_INTERVAL = int(os.getenv("SCRAPE_INTERVAL", "15"))  # secondi

# Definizione metriche

# Coordinator raggiungibile?
coordinator_up = Gauge(
    'measurex_coordinator_up',
    'Il coordinator Measure-X risponde (1=up, 0=down)'
)

# Probe online
probe_online = Gauge(
    'measurex_probe_online',
    'Probe online dal punto di vista di Measure-X (1=online)',
    ['probe_id', 'probe_ip', 'probe_mac']
)

probes_online_total = Gauge(
    'measurex_probes_online_total',
    'Numero totale di probe online in questo momento'
)

# Esperimenti attivi
experiment_running = Gauge(
    'measurex_experiment_running',
    "C'è almeno un esperimento in corso (1=sì, 0=no)"
)

active_measurements_total = Gauge(
    'measurex_active_measurements_total',
    'Numero di misurazioni attive in questo momento'
)

active_measurement = Gauge(
    'measurex_active_measurement',
    'Misurazione attiva per tipo',
    ['measurement_id', 'type']
)


def collect():
    """Interroga il coordinator e aggiorna le metriche Prometheus."""
    try:
        health = requests.get(f"{COORDINATOR_URL}/health", timeout=3)
        if health.status_code != 200:
            raise Exception(f"Health check fallito: {health.status_code}")
        coordinator_up.set(1)

        status = requests.get(f"{COORDINATOR_URL}/status", timeout=3).json()

        probe_online.clear()
        active_measurement.clear()

        for probe_id, info in status["probes_online"].items():
            probe_online.labels(
                probe_id=probe_id,
                probe_ip=info.get("ip", "unknown"),
                probe_mac=info.get("mac", "unknown")
            ).set(1)

        probes_online_total.set(status["probes_online_count"])

        active_measurements_total.set(status["active_measurements_count"])
        experiment_running.set(1 if status["active_measurements_count"] > 0 else 0)

        for msm_id, msm_type in status["active_measurements"].items():
            active_measurement.labels(
                measurement_id=str(msm_id),
                type=msm_type
            ).set(1)

        print(f"[OK] probe online: {status['probes_online_count']} | "
              f"misurazioni attive: {status['active_measurements_count']}")

    except Exception as e:
        coordinator_up.set(0)
        probes_online_total.set(0)
        active_measurements_total.set(0)
        experiment_running.set(0)
        probe_online.clear()
        active_measurement.clear()
        print(f"[ERRORE] coordinator non raggiungibile: {e}")


if __name__ == "__main__":
    print(f"MeasureX Exporter avviato sulla porta {EXPORTER_PORT}")
    print(f"Coordinator: {COORDINATOR_URL}")
    print(f"Intervallo di scraping: {SCRAPE_INTERVAL}s")

    stop_event = threading.Event()

    def handle_shutdown(sig, frame):
        print(f"\n[INFO] Segnale {sig} ricevuto, arresto MeasureX Exporter...")
        stop_event.set()

    signal.signal(signal.SIGINT, handle_shutdown)
    signal.signal(signal.SIGTERM, handle_shutdown)

    start_http_server(EXPORTER_PORT)

    try:
        while not stop_event.is_set():
            collect()
            stop_event.wait(SCRAPE_INTERVAL)
    except KeyboardInterrupt:
        pass
    print("[INFO] MeasureX Exporter terminato.")
