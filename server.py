import json
import os
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


ROOT = Path(__file__).resolve().parent
MAX_REQUEST_BYTES = 16 * 1024
SESSION_SECONDS = 14 * 24 * 60 * 60
STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/script.js": ("script.js", "text/javascript; charset=utf-8"),
}
sessions = {}
sessions_lock = threading.Lock()


def load_local_environment():
    env_file = ROOT / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        key, separator, value = line.partition("=")
        if separator and key.strip() and not key.lstrip().startswith("#"):
            os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def supabase_config():
    load_local_environment()
    url = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
    key = os.environ.get("SUPABASE_PUBLISHABLE_KEY", "").strip()
    if not url.startswith("https://") or not key:
        raise RuntimeError(
            "Set SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY in the environment or .env file."
        )
    return url, key


def supabase_request(path, method="GET", payload=None, access_token=None):
    base_url, publishable_key = supabase_config()
    api_path = path.lstrip("/")
    if api_path.startswith(("auth/", "rest/")):
        url = "%s/%s" % (base_url, api_path)
    else:
        raise ValueError("Unsupported Supabase API path.")
    headers = {
        "apikey": publishable_key,
        "Authorization": "Bearer %s" % (access_token or publishable_key),
        "Accept": "application/json",
    }
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            response_body = response.read()
            return json.loads(response_body.decode("utf-8")) if response_body else None
    except urllib.error.HTTPError as error:
        response_body = error.read()
        try:
            details = json.loads(response_body.decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            details = {}
        message = (
            details.get("msg")
            or details.get("message")
            or details.get("error_description")
            or details.get("error")
            or "Supabase request failed."
        )
        raise SupabaseError(error.code, str(message)) from error
    except (urllib.error.URLError, TimeoutError) as error:
        raise SupabaseError(HTTPStatus.BAD_GATEWAY, "Could not connect to Supabase.") from error


class SupabaseError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def normalize_user(user):
    metadata = user.get("user_metadata") or {}
    return {
        "id": user.get("id"),
        "name": metadata.get("name") or user.get("email", "").split("@")[0],
        "email": user.get("email", ""),
    }


def create_session(auth_result):
    access_token = auth_result.get("access_token")
    refresh_token = auth_result.get("refresh_token")
    if not access_token or not refresh_token:
        raise SupabaseError(HTTPStatus.BAD_GATEWAY, "Supabase did not return a login session.")
    session_id = secrets.token_urlsafe(32)
    session = {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "expires_at": time.time() + int(auth_result.get("expires_in", 3600)),
        "user": normalize_user(auth_result.get("user") or {}),
    }
    with sessions_lock:
        sessions[session_id] = session
    return session_id, session


def get_session(session_id):
    if not session_id:
        return None
    with sessions_lock:
        session = sessions.get(session_id)
    if session is None:
        return None
    if session["expires_at"] > time.time() + 30:
        return session
    try:
        refreshed = supabase_request(
            "auth/v1/token?grant_type=refresh_token",
            method="POST",
            payload={"refresh_token": session["refresh_token"]},
        )
        session["access_token"] = refreshed["access_token"]
        session["refresh_token"] = refreshed.get("refresh_token", session["refresh_token"])
        session["expires_at"] = time.time() + int(refreshed.get("expires_in", 3600))
        session["user"] = normalize_user(refreshed.get("user") or session["user"])
        return session
    except (SupabaseError, KeyError):
        with sessions_lock:
            sessions.pop(session_id, None)
        return None


class PizzaRequestHandler(BaseHTTPRequestHandler):
    server_version = "PizzaDemo/2.0"

    def end_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "img-src 'self' data:; base-uri 'none'; frame-ancestors 'none'; "
            "form-action 'self'",
        )
        super().end_headers()

    def log_message(self, format_string, *args):
        print("%s - %s" % (self.address_string(), format_string % args))

    def send_json(self, status, payload, extra_headers=None):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if extra_headers:
            for name, value in extra_headers:
                self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def send_cookie(self, session_id, max_age):
        return (
            "pizza_session=%s; Path=/; HttpOnly; SameSite=Lax; Max-Age=%d"
            % (session_id, max_age)
        )

    def read_json(self):
        if self.headers.get_content_type() != "application/json":
            raise ValueError("Request must use application/json.")
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError as error:
            raise ValueError("Invalid request length.") from error
        if length < 1 or length > MAX_REQUEST_BYTES:
            raise ValueError("Request body must be between 1 byte and 16 KB.")
        try:
            payload = json.loads(self.rfile.read(length))
        except (json.JSONDecodeError, UnicodeDecodeError) as error:
            raise ValueError("Request body must contain valid JSON.") from error
        if not isinstance(payload, dict):
            raise ValueError("Request body must be a JSON object.")
        return payload

    def valid_origin(self):
        origin = self.headers.get("Origin")
        if origin is None:
            return True
        parsed = urllib.parse.urlsplit(origin)
        return (
            parsed.scheme in ("http", "https")
            and parsed.netloc == self.headers.get("Host")
            and not parsed.path
            and not parsed.query
            and not parsed.fragment
        )

    def session_id(self):
        cookie = SimpleCookie()
        try:
            cookie.load(self.headers.get("Cookie", ""))
        except (TypeError, ValueError):
            return None
        morsel = cookie.get("pizza_session")
        return morsel.value if morsel else None

    def authenticated_session(self):
        return get_session(self.session_id())

    def handle_api(self, method, path):
        if method in ("POST", "PATCH", "DELETE") and not self.valid_origin():
            self.send_json(HTTPStatus.FORBIDDEN, {"error": "Request origin is not allowed."})
            return
        payload = {}
        if method in ("POST", "PATCH", "DELETE"):
            try:
                payload = self.read_json()
            except ValueError as error:
                self.send_json(HTTPStatus.BAD_REQUEST, {"error": str(error)})
                return
        try:
            self.route_api(method, path, payload)
        except SupabaseError as error:
            status = error.status if 400 <= error.status <= 599 else HTTPStatus.BAD_GATEWAY
            self.send_json(status, {"error": str(error)})

    def route_api(self, method, path, payload):
        if method == "GET" and path == "/api/health":
            supabase_config()
            self.send_json(HTTPStatus.OK, {"ok": True, "database": "Supabase"})
            return
        if method == "GET" and path == "/api/menu":
            pizzas = supabase_request(
                "rest/v1/pizzas?select=id,name,description,price,emoji,category"
                "&active=eq.true&order=id.asc"
            )
            self.send_json(HTTPStatus.OK, {"pizzas": pizzas})
            return
        if method == "GET" and path == "/api/auth/me":
            session = self.authenticated_session()
            self.send_json(HTTPStatus.OK, {"user": session["user"] if session else None})
            return
        if method == "POST" and path == "/api/auth/register":
            self.register(payload)
            return
        if method == "POST" and path == "/api/auth/login":
            self.login(payload)
            return
        if method == "POST" and path == "/api/auth/logout":
            self.logout()
            return
        if method == "GET" and path == "/api/orders":
            self.list_orders()
            return
        if method == "POST" and path == "/api/orders":
            self.create_order(payload)
            return
        if method == "POST" and path == "/api/orders/cancel":
            self.cancel_order(payload)
            return
        self.send_json(HTTPStatus.NOT_FOUND, {"error": "API endpoint not found."})

    def register(self, payload):
        name = payload.get("name")
        email = payload.get("email")
        password = payload.get("password")
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Enter a name of 1 to 80 characters."})
            return
        if (
            not isinstance(email, str)
            or len(email) > 254
            or email.count("@") != 1
            or any(character.isspace() for character in email)
        ):
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Enter a valid email address."})
            return
        if not isinstance(password, str) or not 8 <= len(password) <= 128:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Password must be 8 to 128 characters."})
            return
        result = supabase_request(
            "auth/v1/signup",
            method="POST",
            payload={
                "email": email.strip().lower(),
                "password": password,
                "data": {"name": name.strip()},
            },
        )
        if not result.get("access_token"):
            self.send_json(
                HTTPStatus.ACCEPTED,
                {"confirmation_required": True, "message": "Check your email to confirm your account, then log in."},
            )
            return
        session_id, session = create_session(result)
        self.send_json(
            HTTPStatus.CREATED,
            {"user": session["user"]},
            [("Set-Cookie", self.send_cookie(session_id, SESSION_SECONDS))],
        )

    def login(self, payload):
        email = payload.get("email")
        password = payload.get("password")
        if (
            not isinstance(email, str)
            or len(email) > 254
            or not isinstance(password, str)
            or not 1 <= len(password) <= 128
        ):
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Enter a valid email and password."})
            return
        result = supabase_request(
            "auth/v1/token?grant_type=password",
            method="POST",
            payload={"email": email.strip().lower(), "password": password},
        )
        session_id, session = create_session(result)
        self.send_json(
            HTTPStatus.OK,
            {"user": session["user"]},
            [("Set-Cookie", self.send_cookie(session_id, SESSION_SECONDS))],
        )

    def logout(self):
        session_id = self.session_id()
        session = self.authenticated_session()
        if session:
            try:
                supabase_request(
                    "auth/v1/logout",
                    method="POST",
                    access_token=session["access_token"],
                )
            finally:
                with sessions_lock:
                    sessions.pop(session_id, None)
        self.send_json(
            HTTPStatus.OK,
            {"ok": True},
            [("Set-Cookie", self.send_cookie("", 0))],
        )

    def require_session(self):
        session = self.authenticated_session()
        if not session:
            self.send_json(HTTPStatus.UNAUTHORIZED, {"error": "Please log in to continue."})
            return None
        return session

    def list_orders(self):
        session = self.require_session()
        if not session:
            return
        orders = supabase_request(
            "rest/v1/orders?select=id,customer_name,delivery_address,status,total,created_at,"
            "order_items(id,pizza_id,quantity,unit_price,pizzas(name))"
            "&order=created_at.desc&limit=50",
            access_token=session["access_token"],
        )
        self.send_json(HTTPStatus.OK, {"orders": orders})

    def create_order(self, payload):
        session = self.require_session()
        if not session:
            return
        name = payload.get("customer_name")
        address = payload.get("delivery_address")
        items = payload.get("items")
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Enter a name of 1 to 80 characters."})
            return
        if not isinstance(address, str) or not 5 <= len(address.strip()) <= 500:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Enter a delivery address of 5 to 500 characters."})
            return
        if not isinstance(items, list) or not 1 <= len(items) <= 20:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Your order must contain 1 to 20 items."})
            return
        clean_items = []
        for item in items:
            if (
                not isinstance(item, dict)
                or not isinstance(item.get("pizza_id"), int)
                or isinstance(item.get("pizza_id"), bool)
                or not isinstance(item.get("quantity"), int)
                or isinstance(item.get("quantity"), bool)
                or not 1 <= item["quantity"] <= 20
            ):
                self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Order contains an invalid pizza or quantity."})
                return
            clean_items.append({"pizza_id": item["pizza_id"], "quantity": item["quantity"]})
        order_id = supabase_request(
            "rest/v1/rpc/place_order",
            method="POST",
            payload={
                "p_customer_name": name.strip(),
                "p_delivery_address": address.strip(),
                "p_items": clean_items,
            },
            access_token=session["access_token"],
        )
        self.send_json(HTTPStatus.CREATED, {"order_id": order_id})

    def cancel_order(self, payload):
        session = self.require_session()
        if not session:
            return
        order_id = payload.get("order_id")
        if not isinstance(order_id, str) or len(order_id) != 36:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid order ID."})
            return
        cancelled = supabase_request(
            "rest/v1/rpc/cancel_order",
            method="POST",
            payload={"p_order_id": order_id},
            access_token=session["access_token"],
        )
        if not cancelled:
            self.send_json(HTTPStatus.CONFLICT, {"error": "Only your pending orders can be cancelled."})
            return
        self.send_json(HTTPStatus.OK, {"ok": True})

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path.startswith("/api/"):
            self.handle_api("GET", path)
            return
        static_file = STATIC_FILES.get(path)
        if static_file is None:
            self.send_json(HTTPStatus.NOT_FOUND, {"error": "Page not found."})
            return
        filename, content_type = static_file
        body = (ROOT / filename).read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        self.handle_api("POST", self.path.split("?", 1)[0])


def main():
    try:
        supabase_config()
    except RuntimeError as error:
        raise SystemExit(str(error)) from error
    server = ThreadingHTTPServer(("127.0.0.1", 8000), PizzaRequestHandler)
    print("Pizza project running at http://127.0.0.1:8000")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping server.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
