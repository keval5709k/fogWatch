"""Local HTTP adapter for exercising the FogWatch Lambda handler.

Uses live METAR data and ephemeral in-memory observation history.
Does not connect to AWS services.
"""

import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))

from dataclasses import replace

from fogwatch.api_handler import handler
from fogwatch.config import load_config


class InMemoryDashboardStorage:
    """Minimal observation storage implementing the handler's dashboard contract."""

    def __init__(self):
        self._observations = {}
        self._lock = Lock()

    def save_distinct_observation(self, metar, risk, now=None):
        if not metar.observed_at or risk.risk_score is None:
            return False

        key = (metar.airport_code, metar.observed_at)
        item = {
            "airportCode": metar.airport_code,
            "observedAt": metar.observed_at,
            "visibility": metar.visibility_km,
            "weather": metar.weather,
            "cloudCeiling": metar.cloud_ceiling_ft,
            "windSpeed": metar.wind_speed_kt,
            "windGust": metar.wind_gust_kt,
            "riskScore": risk.risk_score,
            "riskLevel": risk.risk_level,
            "rawMetar": metar.raw_metar,
            "dataStatus": risk.data_status,
        }

        with self._lock:
            if key in self._observations:
                return False
            self._observations[key] = item

        return True

    def get_airport_history(self, airport_code, limit=48):
        with self._lock:
            items = [
                dict(item)
                for (code, _), item in self._observations.items()
                if code == airport_code
            ]

        items.sort(key=lambda item: item["observedAt"], reverse=True)
        return items[:limit]


class FogWatchLocalHandler(BaseHTTPRequestHandler):
    config = None
    storage = None

    def _handle(self):
        parsed_path = urlsplit(self.path).path

        # Do not simulate trip persistence or email subscriptions locally.
        if parsed_path == "/trips" or parsed_path.startswith("/trips/"):
            body = json.dumps({
                "error": "Trip routes require AWS-backed storage and SNS."
            }).encode()
            self.send_response(501)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        body = None
        if self.command in ("POST", "PUT", "PATCH"):
            length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(length).decode("utf-8") if length else None

        event = {
            "version": "2.0",
            "rawPath": parsed_path,
            "headers": {key.lower(): value for key, value in self.headers.items()},
            "body": body,
            "isBase64Encoded": False,
            "requestContext": {
                "http": {"method": self.command}
            },
        }

        result = handler(
            event,
            storage=self.storage,
            config=self.config,
            bedrock_client=None,
            sns_client=None,
        )

        response_body = result.get("body", "")
        encoded = response_body.encode("utf-8") if isinstance(response_body, str) else response_body

        self.send_response(result["statusCode"])
        for key, value in result.get("headers", {}).items():
            self.send_header(key, str(value))
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()

        if encoded:
            self.wfile.write(encoded)

    def do_GET(self):
        self._handle()

    def do_POST(self):
        self._handle()

    def do_DELETE(self):
        self._handle()

    def do_OPTIONS(self):
        self._handle()

    def log_message(self, fmt, *args):
        print("[FogWatch local] " + fmt % args)


def main():
    config = replace(
        load_config(),
        bedrock_model_id="",
        allowed_origins=("http://localhost:5173", "http://127.0.0.1:5173"),
    )

    server = ThreadingHTTPServer(("127.0.0.1", 8000), FogWatchLocalHandler)
    FogWatchLocalHandler.config = config
    FogWatchLocalHandler.storage = InMemoryDashboardStorage()

    print("FogWatch local API: http://127.0.0.1:8000")
    print("METAR: live AviationWeather.gov")
    print("History: in-memory; cleared when server stops")
    print("AWS: not connected")
    print("Press Ctrl+C to stop.")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping FogWatch local API.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
