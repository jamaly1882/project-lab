"""ضمانات launcher بأن العميل لا يفتح قاعدة البيانات المركزية مباشرة."""

import os
import sqlite3
import sys
import tempfile
import types
import unittest
from unittest import mock


class DesktopNetworkSafetyTests(unittest.TestCase):
    @staticmethod
    def _desktop():
        sys.modules.setdefault("webview", types.ModuleType("webview"))
        import desktop_django

        return desktop_django

    def test_client_skips_database_seed_migration_and_backup(self):
        desktop = self._desktop()
        with tempfile.TemporaryDirectory() as directory:
            database = os.path.join(directory, "client.sqlite3")
            with mock.patch.object(desktop, "IS_NETWORK_CLIENT", True), \
                 mock.patch.object(desktop, "DATABASE_PATH", database), \
                 mock.patch.object(desktop, "write_log"):
                self.assertTrue(desktop.prepare_database())
                self.assertTrue(desktop.migrate_database())
                self.assertFalse(desktop.backup_database())
                self.assertFalse(os.path.exists(database))

    def test_server_never_replaces_central_database_with_a_new_seed(self):
        desktop = self._desktop()
        with tempfile.TemporaryDirectory() as directory:
            current = os.path.join(directory, "central.sqlite3")
            bundled = os.path.join(directory, "new-seed.sqlite3")
            for path, value in ((current, "central-data"), (bundled, "seed")):
                connection = sqlite3.connect(path)
                with connection:
                    connection.execute("CREATE TABLE marker (value TEXT)")
                    connection.execute(
                        "INSERT INTO marker (value) VALUES (?)", (value,)
                    )
                connection.close()

            with mock.patch.object(desktop, "IS_NETWORK_CLIENT", False), \
                 mock.patch.object(desktop, "IS_NETWORK_SERVER", True), \
                 mock.patch.object(desktop, "DATABASE_PATH", current), \
                 mock.patch.object(desktop, "INITIAL_DATABASE_PATH", bundled), \
                 mock.patch.object(desktop, "write_log"):
                self.assertTrue(desktop.prepare_database())

            connection = sqlite3.connect(current)
            try:
                self.assertEqual(
                    connection.execute("SELECT value FROM marker").fetchone()[0],
                    "central-data",
                )
            finally:
                connection.close()
