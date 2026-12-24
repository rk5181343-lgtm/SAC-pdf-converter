"""Optional session gate for the shared firm workspace."""
import json
import os
from datetime import timedelta
from urllib.parse import urlsplit, unquote

from flask import abort, g, redirect, request, session
from werkzeug.security import check_password_hash


def install(app):
    raw = os.getenv("SAC_USERS")
    users = json.loads(raw) if raw is not None else {}
    if raw is not None:
        secret = os.getenv("SAC_SESSION_SECRET", "")
        if not isinstance(users, dict) or not users or len(secret) < 32:
            raise RuntimeError("Configure SAC_USERS and a strong SAC_SESSION_SECRET")
        for user in users.values():
            clients = user.get("clients", [""])
            if not isinstance(clients, list) or not clients or any(
                not isinstance(c, str) or len(c) > 120 for c in clients
            ):
                raise RuntimeError("Configure clients as an array of workspace names")
            if user["role"] not in {"staff", "manager", "admin"} or not user["hash"]:
                raise RuntimeError("Invalid SAC_USERS record")
        app.config.update(SECRET_KEY=secret, SESSION_COOKIE_SECURE=True,
                          SESSION_COOKIE_SAMESITE="Strict", SESSION_COOKIE_HTTPONLY=True,
                          PERMANENT_SESSION_LIFETIME=timedelta(hours=2))

    @app.after_request
    def headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.endpoint != "static":
            response.headers["Cache-Control"] = "private, no-store"
        if users and request.path.startswith("/api/"):
            app.logger.info("actor=%r method=%s endpoint=%s id=%r status=%s",
                            g.get("actor"), request.method, request.endpoint,
                            request.view_args, response.status_code)
        return response

    @app.before_request
    def authorize():
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            origin = request.headers.get("Origin")
            if request.headers.get("Sec-Fetch-Site") == "cross-site" or (
                origin and urlsplit(origin).netloc != request.host
            ):
                abort(403)
        if not users or request.endpoint in ("static", "login"):
            return
        g.actor = session.get("actor")
        user = users.get(g.actor)
        if not user:
            if request.path.startswith("/api/"):
                return {"error": "Sign in again to continue."}, 401
            return redirect("/login")
        clients = user.get("clients", [""])
        g.client = session.get("client", clients[0])
        if g.client not in clients:
            session.clear()
            abort(403)
        expected = request.headers.get("X-SAC-Client")
        if expected is not None and unquote(expected) != g.client:
            return {"error": "Client changed in another tab. Refresh before continuing."}, 409
        if request.path == "/api/library/clear" and user["role"] != "admin":
            abort(403)
        if request.method == "DELETE" and user["role"] == "staff":
            abort(403)

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if not users:
            return redirect("/")
        if request.method == "POST":
            name = request.form.get("username", "")
            user = users.get(name)
            if user and check_password_hash(user["hash"], request.form.get("password", "")):
                session.clear()
                session.permanent = True
                session["actor"] = name
                return redirect("/")
            return 'Sign-in failed. <a href="/login">Try again</a>', 401
        return """<!doctype html><meta name="viewport" content="width=device-width">
        <title>Sign in · SAC</title><link rel="stylesheet" href="/assets/app.css">
        <main style="max-width:380px;margin:12vh auto;padding:24px">
        <h1>SAC Financial Workspace</h1><form method="post">
        <p><label>Username <input name="username" autocomplete="username" required></label></p>
        <p><label>Password <input name="password" type="password" autocomplete="current-password" required></label></p>
        <button class="primary">Sign in</button></form></main>"""

    @app.get("/api/session")
    def identity():
        user = users.get(g.get("actor"), {})
        return {"authenticated": bool(users), "role": user.get("role"),
                "client": g.get("client", ""), "clients": user.get("clients", [""])}

    @app.post("/workspace")
    def switch_client():
        client = request.form.get("client")
        if not users or client not in users[g.actor].get("clients", [""]):
            abort(403)
        session["client"] = client
        return redirect("/")

    @app.post("/logout")
    def logout():
        if users:
            session.clear()
        return redirect("/")
