"""SQLite مع WAL ومهلة انتظار لطلبات الأجهزة المتزامنة.

يورث محرك Django الأصلي كاملًا، ويضيف فقط إعدادات اتصال الشبكة. لا يُفتح
ملف قاعدة البيانات من أجهزة العملاء؛ هذا المحرك يعمل داخل خادم المدير فقط.
"""

import os

from django.db.backends.sqlite3.base import DatabaseWrapper as SQLiteDatabaseWrapper


class DatabaseWrapper(SQLiteDatabaseWrapper):
    def init_connection_state(self):
        # نحتفظ بتهيئة Django الأصلية قبل إضافة إعدادات الشبكة.
        super().init_connection_state()
        timeout_ms = int(
            os.environ.get("EREA_SQLITE_BUSY_TIMEOUT_MS", "20000")
        )
        cursor = self.connection.cursor()
        try:
            cursor.execute("PRAGMA busy_timeout = {}".format(timeout_ms))
            # WAL يسمح للقراء بالاستمرار أثناء كتابة طلب آخر. تظل مهلة
            # الانتظار مطلوبة لأن SQLite ينسق الكتّاب على ملف واحد.
            cursor.execute("PRAGMA journal_mode = WAL")
            cursor.execute("PRAGMA synchronous = NORMAL")
        finally:
            cursor.close()
