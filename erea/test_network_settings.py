"""اختبارات إعدادات الشبكة في عملية Python مستقلة."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class NetworkSettingsTests(unittest.TestCase):
    def _load_settings(self, mode, directory):
        environment = os.environ.copy()
        for key in (
            "EREA_APP_DIR",
            "EREA_DATABASE_PATH",
            "EREA_MEDIA_PATH",
            "EREA_NETWORK_CONFIG",
            "EREA_DEVICE_ROLE",
            "EREA_DEPLOYMENT_ROLE",
            "EREA_LISTEN_HOST",
        ):
            environment.pop(key, None)
        environment.update(
            {
                "DJANGO_SETTINGS_MODULE": "erea.settings",
                "EREA_DEPLOYMENT_MODE": mode,
                "EREA_SERVER_HOST": "192.168.10.1",
                "EREA_PORT": "8000",
                "LOCALAPPDATA": directory,
                # هذه القيم يجب أن تُتجاهل في وضع الشبكة.
                "EREA_EXTRA_HOST": "192.168.10.2,preview.example",
                "EREA_ALLOWED_HOSTS": "192.168.10.3",
                "EREA_PREVIEW_HOST": "123-preview.e2b.app",
            }
        )
        if mode == "server":
            environment["EREA_SECRET_KEY"] = "network-test-secret"
        else:
            environment.pop("EREA_SECRET_KEY", None)
        executable = os.path.join(directory, "erea.exe")
        bundle = os.path.join(directory, "bundle")
        code = """
import json
import sys
sys.frozen = True
sys.executable = {executable!r}
sys._MEIPASS = {bundle!r}
from django.conf import settings
print(json.dumps({{
    'allowed_hosts': settings.ALLOWED_HOSTS,
    'csrf_origins': settings.CSRF_TRUSTED_ORIGINS,
    'middleware': settings.MIDDLEWARE,
    'debug': settings.DEBUG,
    'session_engine': settings.SESSION_ENGINE,
    'database_path': str(settings.DATABASE_PATH),
    'media_root': str(settings.MEDIA_ROOT),
}}, ensure_ascii=False))
""".format(executable=executable, bundle=bundle)
        result = subprocess.run(
            [sys.executable, "-c", code],
            cwd=Path(__file__).resolve().parent.parent,
            env=environment,
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(
            result.returncode,
            0,
            msg=result.stdout + result.stderr,
        )
        return json.loads(result.stdout.strip().splitlines()[-1])

    def test_manager_has_only_manager_host_policy_and_central_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            values = self._load_settings("server", directory)
            data_dir = Path(directory) / "Erea" / "data"

        self.assertEqual(
            values["allowed_hosts"],
            ["127.0.0.1", "localhost", "192.168.10.1"],
        )
        self.assertEqual(
            values["csrf_origins"],
            [
                "http://127.0.0.1:8000",
                "http://localhost:8000",
                "http://192.168.10.1:8000",
            ],
        )
        self.assertNotIn(
            "erea.middleware.PreviewEmbedMiddleware",
            values["middleware"],
        )
        self.assertFalse(values["debug"])
        self.assertEqual(
            values["session_engine"],
            "django.contrib.sessions.backends.db",
        )
        self.assertEqual(values["database_path"], str(data_dir / "db.sqlite3"))
        self.assertEqual(values["media_root"], str(data_dir / "media"))

    def test_client_does_not_create_data_database_media_or_secret_files(self):
        with tempfile.TemporaryDirectory() as directory:
            values = self._load_settings("client", directory)
            data_dir = Path(directory) / "Erea" / "data"
            self.assertFalse(data_dir.exists())
            self.assertFalse((data_dir / "db.sqlite3").exists())
            self.assertFalse((data_dir / "media").exists())
            self.assertFalse((data_dir / ".secret_key").exists())

        self.assertNotIn(
            "erea.middleware.PreviewEmbedMiddleware",
            values["middleware"],
        )
        self.assertNotIn("192.168.10.2", values["allowed_hosts"])
        self.assertNotIn("192.168.10.3", values["allowed_hosts"])
        self.assertFalse(any("e2b" in origin for origin in values["csrf_origins"]))
