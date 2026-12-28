"""اختبارات إعداد الأجهزة الثلاثة وحماية الدخول في وضع الشبكة."""

import os
import tempfile
import unittest
from types import SimpleNamespace

from django.conf import settings
from django.contrib.auth.models import AnonymousUser
from django.http import HttpResponse
from django.test import RequestFactory, SimpleTestCase, override_settings

from .deployment import (
    DeploymentError,
    apply_environment,
    get_default_config_path,
    resolve_deployment,
)
from .desktop_security import DesktopOnlyMiddleware, NetworkAuthenticationMiddleware
from .middleware import PreviewEmbedMiddleware


class DeploymentConfigurationTests(unittest.TestCase):
    def test_manager_is_the_only_server_and_clients_use_its_address(self):
        manager = resolve_deployment(
            ["--device-role", "manager"], {}, config_path="missing.json"
        )
        self.assertEqual(manager["mode"], "server")
        self.assertEqual(manager["server_host"], "192.168.10.1")
        self.assertEqual(manager["listen_host"], "0.0.0.0")
        self.assertEqual(
            manager["server_url"], "http://192.168.10.1:8000/"
        )

        for role in ("engineer", "coordinator"):
            with self.subTest(role=role):
                client = resolve_deployment(
                    ["--device-role", role], {}, config_path="missing.json"
                )
                self.assertEqual(client["mode"], "client")
                self.assertEqual(client["listen_host"], "")
                self.assertEqual(client["server_url"], manager["server_url"])

    def test_standalone_remains_the_default(self):
        local = resolve_deployment([], {}, config_path="missing.json")
        self.assertEqual(local["mode"], "local")
        self.assertEqual(local["listen_host"], "127.0.0.1")
        self.assertEqual(local["server_url"], "http://192.168.10.1:8000/")

        uppercase_server = resolve_deployment(
            [],
            {"EREA_DEPLOYMENT_MODE": "SERVER"},
            config_path="missing.json",
        )
        self.assertEqual(uppercase_server["mode"], "server")

    def test_default_config_path_does_not_depend_on_working_directory(self):
        expected = get_default_config_path()
        previous = os.getcwd()
        with tempfile.TemporaryDirectory() as directory:
            try:
                os.chdir(directory)
                config = resolve_deployment([], {}, config_path=None)
            finally:
                os.chdir(previous)

        self.assertEqual(config["config_path"], expected)
        self.assertNotEqual(
            config["config_path"],
            os.path.join(directory, "erea_network.json"),
        )

    def test_relative_app_directory_is_not_resolved_from_launch_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            previous = os.getcwd()
            try:
                os.chdir(directory)
                path = get_default_config_path(
                    {"EREA_APP_DIR": "relative-app"}
                )
            finally:
                os.chdir(previous)

        self.assertTrue(os.path.isabs(path))
        self.assertNotEqual(
            path,
            os.path.join(directory, "relative-app", "erea_network.json"),
        )

    def test_json_and_environment_can_select_a_client(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "network.json")
            with open(path, "w", encoding="utf-8") as config_file:
                config_file.write(
                    '{"role":"coordinator","server_host":"192.168.10.1","port":8000}'
                )
            config = resolve_deployment([], {}, config_path=path)
            self.assertEqual(config["mode"], "client")
            self.assertEqual(config["role"], "coordinator")

            environment = {}
            apply_environment(config, environment)
            self.assertEqual(environment["EREA_DEPLOYMENT_MODE"], "client")
            self.assertEqual(environment["EREA_SERVER_HOST"], "192.168.10.1")
            self.assertNotIn("EREA_DATABASE_PATH", environment)

    def test_invalid_role_and_port_are_rejected(self):
        with self.assertRaises(DeploymentError):
            resolve_deployment(
                ["--device-role", "unknown"], {}, config_path="missing.json"
            )
        with self.assertRaises(DeploymentError):
            resolve_deployment(
                ["--device-role", "manager", "--port", "70000"],
                {},
                config_path="missing.json",
            )


@override_settings(
    IS_FROZEN=True,
    EREA_DEPLOYMENT_MODE="server",
    DESKTOP_ACCESS_TOKEN="",
)
class NetworkDesktopSecurityTests(SimpleTestCase):
    def test_network_server_does_not_require_a_local_exe_token(self):
        request = RequestFactory().get(
            "/health/", HTTP_HOST="192.168.10.1:8000"
        )
        response = DesktopOnlyMiddleware(
            lambda _request: HttpResponse("ok")
        )(request)
        self.assertEqual(response.status_code, 200)

    @override_settings(EREA_DEPLOYMENT_MODE="local")
    def test_local_frozen_mode_still_requires_the_exe_token(self):
        request = RequestFactory().get(
            "/", HTTP_HOST="127.0.0.1:8000"
        )
        response = DesktopOnlyMiddleware(
            lambda _request: HttpResponse("ok")
        )(request)
        self.assertEqual(response.status_code, 403)

    @override_settings(EREA_DEPLOYMENT_MODE="local")
    def test_local_frozen_health_is_public_for_the_launcher(self):
        response = self.client.get(
            "/health/", HTTP_HOST="127.0.0.1:8000"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["service"], "erea")


@override_settings(
    EREA_DEPLOYMENT_MODE="server",
    IS_NETWORKED=True,
    ALLOWED_HOSTS=["192.168.10.1"],
    CSRF_TRUSTED_ORIGINS=["http://192.168.10.1:8000"],
)
class NetworkPreviewMiddlewareTests(SimpleTestCase):
    def test_preview_request_cannot_change_network_host_policy(self):
        request = RequestFactory().get(
            "/",
            HTTP_HOST="123-abc.e2b.app",
            HTTP_X_FRAME_OPTIONS="DENY",
        )
        response = HttpResponse("ok")
        response["X-Frame-Options"] = "DENY"

        result = PreviewEmbedMiddleware(lambda _request: response)(request)

        self.assertIs(result, response)
        self.assertEqual(result.headers["X-Frame-Options"], "DENY")
        self.assertEqual(
            list(settings.ALLOWED_HOSTS),
            ["192.168.10.1"],
        )
        self.assertEqual(
            list(settings.CSRF_TRUSTED_ORIGINS),
            ["http://192.168.10.1:8000"],
        )


@override_settings(EREA_DEPLOYMENT_MODE="server")
class NetworkAuthenticationMiddlewareTests(SimpleTestCase):
    def _anonymous_request(self, path):
        request = RequestFactory().get(path)
        request.user = AnonymousUser()
        return request

    def test_legacy_unprotected_screen_requires_django_login(self):
        request = self._anonymous_request("/legacy/private-screen/")
        response = NetworkAuthenticationMiddleware(
            lambda _request: HttpResponse("should not open")
        )(request)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response.url,
            "/accounts/login/?next=/legacy/private-screen/",
        )

    def test_login_health_and_static_assets_remain_public(self):
        for path in ("/accounts/login/", "/health/", "/static/css/app.css"):
            with self.subTest(path=path):
                request = self._anonymous_request(path)
                response = NetworkAuthenticationMiddleware(
                    lambda _request: HttpResponse("ok")
                )(request)
                self.assertEqual(response.status_code, 200)

    def test_authenticated_user_can_open_application_screen(self):
        request = self._anonymous_request("/legacy/private-screen/")
        request.user = SimpleNamespace(is_authenticated=True)
        response = NetworkAuthenticationMiddleware(
            lambda _request: HttpResponse("ok")
        )(request)
        self.assertEqual(response.status_code, 200)

    @override_settings(EREA_DEPLOYMENT_MODE="local")
    def test_local_mode_does_not_add_a_second_login_gate(self):
        request = self._anonymous_request("/legacy/private-screen/")
        response = NetworkAuthenticationMiddleware(
            lambda _request: HttpResponse("ok")
        )(request)
        self.assertEqual(response.status_code, 200)
