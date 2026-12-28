"""ضمانات launcher بأن العميل لا يفتح قاعدة البيانات المركزية مباشرة."""

import os
import socket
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

    @staticmethod
    def _main_patches(desktop, **overrides):
        values = {
            "IS_NETWORK_CLIENT": False,
            "IS_NETWORK_SERVER": False,
            "IS_NETWORKED": False,
            "IS_FROZEN": False,
            "acquire_server_lock": mock.Mock(return_value=True),
            "create_desktop_access_token": mock.Mock(return_value=""),
            "prepare_directories": mock.Mock(),
            "prepare_database": mock.Mock(return_value=True),
            "prepare_media_images": mock.Mock(return_value=True),
            "check_wkhtmltopdf": mock.Mock(),
            "backup_database": mock.Mock(return_value=True),
            "migrate_database": mock.Mock(return_value=True),
            "wait_for_django": mock.Mock(return_value=True),
            "show_fatal_error": mock.Mock(),
            "_open_webview": mock.Mock(),
            "release_server_lock": mock.Mock(),
            "hide_logs_folder": mock.Mock(),
            "write_log": mock.Mock(),
            "threading": mock.Mock(),
        }
        values.update(overrides)
        return mock.patch.multiple(desktop, **values)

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
                    connection.execute(
                        "SELECT value FROM marker"
                    ).fetchone()[0],
                    "central-data",
                )
            finally:
                connection.close()

    def test_client_does_not_copy_media_or_create_media_directories(self):
        desktop = self._desktop()
        with tempfile.TemporaryDirectory() as directory:
            media_path = os.path.join(directory, "client-media")
            log_path = os.path.join(directory, "logs")
            with mock.patch.object(desktop, "IS_NETWORK_CLIENT", True), \
                 mock.patch.object(desktop, "MEDIA_PATH", media_path), \
                 mock.patch.object(
                     desktop,
                     "MEDIA_IMAGES_PATH",
                     os.path.join(media_path, "images"),
                 ), \
                 mock.patch.object(desktop, "LOG_PATH", log_path), \
                 mock.patch.object(desktop.shutil, "copy2") as copy2, \
                 mock.patch.object(desktop, "write_log"):
                self.assertTrue(desktop.prepare_media_images())
                desktop.prepare_directories()

            copy2.assert_not_called()
            self.assertFalse(os.path.exists(media_path))
            self.assertTrue(os.path.isdir(log_path))

    def test_backup_failure_does_not_use_raw_copy2(self):
        desktop = self._desktop()
        with tempfile.TemporaryDirectory() as directory:
            database = os.path.join(directory, "central.sqlite3")
            with open(database, "wb") as database_file:
                database_file.write(b"database")
            backup_path = os.path.join(directory, "backup")

            with mock.patch.object(desktop, "IS_NETWORK_CLIENT", False), \
                 mock.patch.object(desktop, "DATABASE_PATH", database), \
                 mock.patch.object(desktop, "BACKUP_PATH", backup_path), \
                 mock.patch.object(
                     desktop,
                     "_sqlite_backup",
                     side_effect=sqlite3.Error("backup failed"),
                 ), \
                 mock.patch.object(desktop.shutil, "copy2") as copy2, \
                 mock.patch.object(desktop, "write_log"):
                self.assertFalse(desktop.backup_database())

            copy2.assert_not_called()

    def test_sqlite_backup_is_atomic_and_preserves_existing_on_failure(self):
        desktop = self._desktop()
        with tempfile.TemporaryDirectory() as directory:
            source = os.path.join(directory, "source.sqlite3")
            destination = os.path.join(directory, "destination.sqlite3")
            invalid = os.path.join(directory, "invalid.sqlite3")
            for path, value in (
                (source, "new-consistent-data"),
                (destination, "old-backup"),
            ):
                connection = sqlite3.connect(path)
                with connection:
                    connection.execute("CREATE TABLE marker (value TEXT)")
                    connection.execute(
                        "INSERT INTO marker (value) VALUES (?)", (value,)
                    )
                connection.close()
            with open(invalid, "wb") as invalid_file:
                invalid_file.write(b"not a sqlite database")

            desktop._sqlite_backup(source, destination)
            connection = sqlite3.connect(destination)
            try:
                self.assertEqual(
                    connection.execute(
                        "SELECT value FROM marker"
                    ).fetchone()[0],
                    "new-consistent-data",
                )
            finally:
                connection.close()

            with self.assertRaises(sqlite3.Error):
                desktop._sqlite_backup(invalid, destination)

            connection = sqlite3.connect(destination)
            try:
                self.assertEqual(
                    connection.execute(
                        "SELECT value FROM marker"
                    ).fetchone()[0],
                    "new-consistent-data",
                )
            finally:
                connection.close()
            self.assertFalse(
                any(
                    name.startswith(".erea-backup-")
                    for name in os.listdir(directory)
                )
            )

    def test_central_server_lock_rejects_a_second_instance(self):
        desktop = self._desktop()
        desktop.release_server_lock()
        probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            probe.bind(("127.0.0.1", 0))
            lock_port = probe.getsockname()[1]
        finally:
            probe.close()

        blocker = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            blocker.bind(("127.0.0.1", lock_port))
            blocker.listen(1)
            with mock.patch.object(desktop, "IS_NETWORK_SERVER", True), \
                 mock.patch.object(desktop, "LOCK_PORT", lock_port), \
                 mock.patch.object(desktop, "write_log"):
                self.assertFalse(desktop.acquire_server_lock())
            blocker.close()
            blocker = None

            with mock.patch.object(desktop, "IS_NETWORK_SERVER", True), \
                 mock.patch.object(desktop, "LOCK_PORT", lock_port), \
                 mock.patch.object(desktop, "write_log"):
                self.assertTrue(desktop.acquire_server_lock())
        finally:
            if blocker is not None:
                blocker.close()
            desktop.release_server_lock()

    def test_frozen_local_instance_uses_application_lock(self):
        desktop = self._desktop()
        desktop.release_server_lock()
        lock_socket = mock.Mock()
        lock_socket.bind.side_effect = OSError("port busy")

        with mock.patch.object(
            desktop.socket,
            "socket",
            return_value=lock_socket,
        ), mock.patch.object(desktop, "IS_FROZEN", True), \
             mock.patch.object(desktop, "IS_NETWORK_SERVER", False), \
             mock.patch.object(desktop, "IS_NETWORK_CLIENT", False), \
             mock.patch.object(desktop, "write_log"):
            self.assertFalse(desktop.acquire_server_lock())

        lock_socket.close.assert_called_once_with()

    def test_wait_for_django_checks_health_payload(self):
        desktop = self._desktop()
        response = mock.MagicMock()
        response.__enter__.return_value = response
        response.status = 200
        response.read.return_value = b'{"status":"ok","service":"erea"}'

        with mock.patch.object(
            desktop.urllib.request,
            "urlopen",
            return_value=response,
        ) as urlopen, mock.patch.object(desktop, "write_log"):
            self.assertTrue(
                desktop.wait_for_django(
                    timeout=1,
                    host="127.0.0.1",
                )
            )

        self.assertIn("/health/", urlopen.call_args.args[0])

    def test_backup_failure_stops_before_migration_and_webview(self):
        desktop = self._desktop()
        with tempfile.TemporaryDirectory() as directory:
            database = os.path.join(directory, "device.sqlite3")
            connection = sqlite3.connect(database)
            connection.close()
            migrate = mock.Mock()
            fatal = mock.Mock()
            open_window = mock.Mock()

            with self._main_patches(
                desktop,
                DATABASE_PATH=database,
                INITIAL_DATABASE_PATH=os.path.join(directory, "missing.sqlite3"),
                backup_database=mock.Mock(return_value=False),
                migrate_database=migrate,
                show_fatal_error=fatal,
                _open_webview=open_window,
            ):
                desktop.main()

            migrate.assert_not_called()
            open_window.assert_not_called()
            fatal.assert_called_once()

    def test_migration_failure_stops_before_django_thread(self):
        desktop = self._desktop()
        with tempfile.TemporaryDirectory() as directory:
            database = os.path.join(directory, "device.sqlite3")
            connection = sqlite3.connect(database)
            connection.close()
            threading = mock.Mock()
            fatal = mock.Mock()
            open_window = mock.Mock()

            with self._main_patches(
                desktop,
                DATABASE_PATH=database,
                INITIAL_DATABASE_PATH=os.path.join(directory, "missing.sqlite3"),
                migrate_database=mock.Mock(return_value=False),
                show_fatal_error=fatal,
                _open_webview=open_window,
                threading=threading,
            ):
                desktop.main()

            threading.Thread.assert_not_called()
            open_window.assert_not_called()
            fatal.assert_called_once()

    def test_first_run_without_seed_still_migrates(self):
        desktop = self._desktop()
        with tempfile.TemporaryDirectory() as directory:
            database = os.path.join(directory, "new.sqlite3")
            backup = mock.Mock()
            migrate = mock.Mock(return_value=True)
            fatal = mock.Mock()
            open_window = mock.Mock()

            with self._main_patches(
                desktop,
                DATABASE_PATH=database,
                INITIAL_DATABASE_PATH=os.path.join(directory, "missing.sqlite3"),
                prepare_database=mock.Mock(return_value=False),
                backup_database=backup,
                migrate_database=migrate,
                show_fatal_error=fatal,
                _open_webview=open_window,
            ):
                desktop.main()

            backup.assert_not_called()
            migrate.assert_called_once_with()
            open_window.assert_called_once()
            fatal.assert_not_called()

    def test_wait_for_django_stops_when_server_thread_exits(self):
        desktop = self._desktop()
        thread = mock.Mock()
        thread.is_alive.return_value = False

        with mock.patch.object(
            desktop.urllib.request,
            "urlopen",
        ) as urlopen, mock.patch.object(desktop, "write_log"):
            self.assertFalse(
                desktop.wait_for_django(
                    timeout=10,
                    django_thread=thread,
                )
            )

        urlopen.assert_not_called()

    def test_backup_database_keeps_old_backups(self):
        desktop = self._desktop()
        with tempfile.TemporaryDirectory() as directory:
            database = os.path.join(directory, "device.sqlite3")
            connection = sqlite3.connect(database)
            with connection:
                connection.execute("CREATE TABLE marker (value TEXT)")
                connection.execute(
                    "INSERT INTO marker (value) VALUES ('current')"
                )
            connection.close()
            backup_dir = os.path.join(directory, "backup")
            os.makedirs(backup_dir)
            old_backups = []
            for index in range(6):
                path = os.path.join(
                    backup_dir,
                    f"old_{index}.sqlite3",
                )
                with open(path, "wb") as backup_file:
                    backup_file.write(b"keep me")
                old_backups.append(path)

            with mock.patch.object(desktop, "IS_NETWORK_CLIENT", False), \
                 mock.patch.object(desktop, "IS_FROZEN", False), \
                 mock.patch.object(desktop, "DATABASE_PATH", database), \
                 mock.patch.object(desktop, "BACKUP_PATH", backup_dir), \
                 mock.patch.object(desktop, "write_log"):
                self.assertTrue(desktop.backup_database())

            for path in old_backups:
                self.assertTrue(os.path.isfile(path))
            self.assertEqual(len(os.listdir(backup_dir)), 7)
