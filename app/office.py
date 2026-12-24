"""Public site only serves the standalone converter. No file handling API."""
from flask import Flask, send_from_directory
from pathlib import Path


def create_office_app():
    app = Flask(__name__, static_folder=None)
    assets = Path(__file__).parent / "static"

    @app.after_request
    def privacy(response):
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; script-src 'unsafe-inline' blob:; worker-src blob:; "
            "style-src 'unsafe-inline'; img-src data:; connect-src 'none'; "
            "frame-ancestors 'none'; form-action 'none'; base-uri 'none'"
        )
        return response

    @app.get("/")
    def home():
        return send_from_directory(assets, "SAC-Offline.html")

    @app.get("/office-offline")
    def download():
        return send_from_directory(assets, "SAC-Offline.html", as_attachment=True)

    @app.get("/api/health")
    def health():
        return {"status":"ok", "conversion":"browser", "uploads":False}

    return app
