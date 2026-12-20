from django.db.backends.sqlite3 import base as sqlite_base
from sqlcipher3 import dbapi2 as sqlcipher_database

from .key_manager import load_key


class CipherDatabase:
    """
    Adapter between Django SQLite backend and SQLCipher.
    """

    def __getattr__(self, name):
        return getattr(sqlcipher_database, name)

    def connect(self, *args, **kwargs):
        conn = sqlcipher_database.connect(*args, **kwargs)

        try:
            key = load_key()
            conn.execute('PRAGMA key = "x\'%s\'"' % key.hex())
            return conn
        except Exception:
            conn.close()
            raise


class SQLCipherCursorWrapper(sqlcipher_database.Cursor):
    """
    Django-compatible cursor wrapper for SQLCipher.
    """

    def execute(self, query, params=None):
        if params is None:
            return super().execute(query)

        query = sqlite_base.FORMAT_QMARK_REGEX.sub('?', query).replace('%%', '%')
        return super().execute(query, params)

    def executemany(self, query, param_list):
        query = sqlite_base.FORMAT_QMARK_REGEX.sub('?', query).replace('%%', '%')
        return super().executemany(query, param_list)


# Django SQLite backend will use SQLCipher for new connections.
sqlite_base.Database = CipherDatabase()


class DatabaseWrapper(sqlite_base.DatabaseWrapper):
    """Django 3.2 backend using SQLCipher."""

    def create_cursor(self, name=None):
        return self.connection.cursor(factory=SQLCipherCursorWrapper)
