"""اختبارات تهيئة اتصال SQLite المركزي."""

import os
import unittest
from unittest import mock

from django.db.backends.sqlite3.base import (
    DatabaseWrapper as SQLiteDatabaseWrapper,
)

from .sqlite_backend.base import DatabaseWrapper


class SQLiteConnectionStateTests(unittest.TestCase):
    def test_parent_initialization_runs_before_network_pragmas(self):
        wrapper = DatabaseWrapper.__new__(DatabaseWrapper)
        connection = mock.Mock()
        cursor = connection.cursor.return_value
        wrapper.connection = connection

        with mock.patch.dict(
            os.environ,
            {"EREA_SQLITE_BUSY_TIMEOUT_MS": "20000"},
        ), mock.patch.object(
            SQLiteDatabaseWrapper,
            "init_connection_state",
        ) as parent_init:
            wrapper.init_connection_state()

        parent_init.assert_called_once_with()
        self.assertEqual(
            cursor.execute.call_args_list[0].args[0],
            "PRAGMA busy_timeout = 20000",
        )
        self.assertEqual(
            cursor.execute.call_args_list[1].args[0],
            "PRAGMA journal_mode = WAL",
        )
        self.assertEqual(
            cursor.execute.call_args_list[2].args[0],
            "PRAGMA synchronous = NORMAL",
        )
        cursor.close.assert_called_once_with()
