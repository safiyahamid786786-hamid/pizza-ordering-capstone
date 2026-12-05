import http.cookiejar
import json
import threading
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch

import server


class SupabaseApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.supabase_patch = patch.object(
            server, "supabase_config", return_value=("https://test.supabase.co", "test-key")
        )
        cls.supabase_patch.start()
        cls.request_patch = patch.object(server, "supabase_request", side_effect=cls.mock_supabase_request)
        cls.request_mock = cls.request_patch.start()
        cls.httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.PizzaRequestHandler)
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()
        cls.base_url = "http://127.0.0.1:%d" % cls.httpd.server_port

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.thread.join()
        cls.request_patch.stop()
        cls.supabase_patch.stop()

    @staticmethod
    def mock_supabase_request(path, method="GET", payload=None, access_token=None):
        if path == "auth/v1/signup":
            return {
                "access_token": "access-token",
                "refresh_token": "refresh-token",
                "expires_in": 3600,
                "user": {
                    "id": "customer-id",
                    "email": payload["email"],
                    "user_metadata": payload["data"],
                },
            }
        if path.startswith("auth/v1/token?"):
            return {
                "access_token": "login-access-token",
                "refresh_token": "login-refresh-token",
                "expires_in": 3600,
                "user": {
                    "id": "customer-id",
                    "email": payload["email"],
                    "user_metadata": {"name": "Customer"},
                },
            }
        if path == "auth/v1/logout":
            return None
        if path.startswith("rest/v1/pizzas?"):
            return [{
                "id": 1,
                "name": "Margherita",
                "description": "Tomato and basil",
                "price": 249,
                "emoji": "🍕",
                "category": "veg",
            }]
        if path.startswith("rest/v1/orders?"):
            return []
        if path == "rest/v1/rpc/place_order":
            return "550e8400-e29b-41d4-a716-446655440000"
        if path == "rest/v1/rpc/cancel_order":
            return True
        raise AssertionError("Unexpected mocked Supabase request: %s" % path)

    def setUp(self):
        self.cookies = http.cookiejar.CookieJar()
        self.client = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.cookies)
        )
        with server.sessions_lock:
            server.sessions.clear()

    def request(self, path, payload=None):
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        headers = {}
        if data is not None:
            headers["Content-Type"] = "application/json"
            headers["Origin"] = self.base_url
        request = urllib.request.Request(self.base_url + path, data=data, headers=headers)
        try:
            response = self.client.open(request)
        except urllib.error.HTTPError as error:
            response = error
        content = response.read().decode("utf-8")
        return response.code, json.loads(content) if content else {}, response.headers

    def test_registration_login_session_and_logout_use_supabase_auth(self):
        status, result, headers = self.request(
            "/api/auth/register",
            {"name": "Customer", "email": "customer@example.com", "password": "long-pass-123"},
        )
        self.assertEqual(status, 201)
        self.assertEqual(result["user"]["name"], "Customer")
        self.assertIn("HttpOnly", headers["Set-Cookie"])

        status, result, _ = self.request("/api/auth/me")
        self.assertEqual(result["user"]["email"], "customer@example.com")

        status, _, _ = self.request("/api/auth/logout", {})
        self.assertEqual(status, 200)
        status, result, _ = self.request("/api/auth/me")
        self.assertIsNone(result["user"])

        status, result, _ = self.request(
            "/api/auth/login",
            {"email": "customer@example.com", "password": "long-pass-123"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(result["user"]["id"], "customer-id")

    def test_menu_and_order_crud_use_online_api(self):
        status, result, _ = self.request("/api/menu")
        self.assertEqual(status, 200)
        self.assertEqual(result["pizzas"][0]["name"], "Margherita")

        status, _, _ = self.request(
            "/api/orders",
            {"customer_name": "Customer", "delivery_address": "Main Street 12", "items": [
                {"pizza_id": 1, "quantity": 2}
            ]},
        )
        self.assertEqual(status, 401)

        self.request(
            "/api/auth/login",
            {"email": "customer@example.com", "password": "long-pass-123"},
        )
        status, result, _ = self.request("/api/orders")
        self.assertEqual(status, 200)
        self.assertEqual(result["orders"], [])

        status, result, _ = self.request(
            "/api/orders",
            {"customer_name": "Customer", "delivery_address": "Main Street 12", "items": [
                {"pizza_id": 1, "quantity": 2}
            ]},
        )
        self.assertEqual(status, 201)
        order_id = result["order_id"]
        status, result, _ = self.request("/api/orders/cancel", {"order_id": order_id})
        self.assertEqual(status, 200)
        self.assertTrue(result["ok"])

    def test_invalid_order_is_rejected_before_supabase_write(self):
        self.request(
            "/api/auth/login",
            {"email": "customer@example.com", "password": "long-pass-123"},
        )
        status, result, _ = self.request(
            "/api/orders",
            {"customer_name": "Customer", "delivery_address": "Road", "items": [
                {"pizza_id": 1, "quantity": 500}
            ]},
        )
        self.assertEqual(status, 400)
        self.assertIn("address", result["error"])

    def test_untrusted_origin_is_rejected(self):
        request = urllib.request.Request(
            self.base_url + "/api/auth/register",
            data=json.dumps(
                {"name": "Customer", "email": "bad@example.com", "password": "long-pass-123"}
            ).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Origin": "http://attacker.example",
            },
        )
        try:
            self.client.open(request)
        except urllib.error.HTTPError as error:
            self.assertEqual(error.code, 403)
            error.close()
        else:
            self.fail("Untrusted origin should be rejected.")


if __name__ == "__main__":
    unittest.main()
