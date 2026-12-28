"""إعداد تشغيل نسخة سطح المكتب في الوضع المحلي أو شبكة المديريات.

هذه الوحدة لا تستورد Django؛ لذلك يمكن ل launcher قراءتها قبل بدء الخادم.
الهدف هو أن تكون نسخة EXE واحدة قادرة على العمل كخادم على جهاز المدير
أو كعميل يتصل بخادم المدير، دون مشاركة ملف SQLite بين الأجهزة.
"""

import argparse
import json
import os
import re
import sys


DEFAULT_SERVER_HOST = "192.168.10.1"
DEFAULT_PORT = 8000
DEFAULT_CONFIG_FILENAME = "erea_network.json"

_ROLE_MODES = {
    "local": "local",
    "standalone": "local",
    "manager": "server",
    "department_head": "server",
    "head": "server",
    "server": "server",
    "engineer": "client",
    "coordinator": "client",
    "client": "client",
}
_HOST_RE = re.compile(r"^[A-Za-z0-9_.-]+$")


def get_default_config_path(environ=None):
    """مسار ثابت لerea_network.json بعيداً عن مجلد التشغيل الحالي."""

    if environ is None:
        environ = os.environ
    if getattr(sys, "frozen", False):
        default_base_dir = os.path.dirname(
            os.path.abspath(sys.executable)
        )
    else:
        default_base_dir = os.path.dirname(
            os.path.dirname(os.path.abspath(__file__))
        )

    base_dir = environ.get("EREA_APP_DIR", "").strip()
    if not base_dir:
        base_dir = default_base_dir
    elif not os.path.isabs(base_dir):
        # لا نسمح لمسار بيئي نسبي بأن يعتمد على مجلد التشغيل.
        base_dir = os.path.join(default_base_dir, base_dir)

    return os.path.abspath(
        os.path.join(base_dir, DEFAULT_CONFIG_FILENAME)
    )


class DeploymentError(ValueError):
    """خطأ واضح في إعداد شبكة الأجهزة."""


def _read_config(path):
    if not path or not os.path.isfile(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as config_file:
            value = json.load(config_file)
    except (OSError, ValueError) as exc:
        raise DeploymentError(
            "تعذر قراءة ملف إعداد الشبكة: {}".format(path)
        ) from exc
    if not isinstance(value, dict):
        raise DeploymentError("ملف إعداد الشبكة يجب أن يحتوي على كائن JSON.")
    return value


def _first_value(*values):
    for value in values:
        if value is not None and str(value).strip():
            return str(value).strip()
    return None


def _parse_port(value):
    try:
        port = int(value)
    except (TypeError, ValueError) as exc:
        raise DeploymentError("منفذ الخادم يجب أن يكون رقماً.") from exc
    if not 1 <= port <= 65535:
        raise DeploymentError("منفذ الخادم يجب أن يكون بين 1 و65535.")
    return port


def _parse_host(value, fallback):
    host = _first_value(value) or fallback
    if not _HOST_RE.match(host):
        raise DeploymentError("عنوان الخادم أو الاستماع غير صالح.")
    return host


def resolve_deployment(argv=None, environ=None, config_path=None):
    """إرجاع إعداد الجهاز من سطر الأوامر/البيئة/ملف JSON.

    الأولوية: سطر الأوامر، ثم متغيرات البيئة، ثم ملف ``erea_network.json``.
    بدون أي إعداد يبقى السلوك القديم محلياً على ``127.0.0.1``.
    """

    if argv is None:
        argv = sys.argv[1:]
    if environ is None:
        environ = os.environ

    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--device-role", "--role", dest="role")
    parser.add_argument("--server-host")
    parser.add_argument("--port")
    parser.add_argument("--listen-host")
    parser.add_argument("--config", dest="config_file")
    args, _unknown = parser.parse_known_args(list(argv))

    selected_config = (
        args.config_file
        or environ.get("EREA_NETWORK_CONFIG")
        or config_path
        or get_default_config_path(environ)
    )
    file_config = _read_config(selected_config)

    role = _first_value(
        args.role,
        environ.get("EREA_DEVICE_ROLE"),
        environ.get("EREA_DEPLOYMENT_ROLE"),
        file_config.get("role"),
    )
    mode_hint = _first_value(environ.get("EREA_DEPLOYMENT_MODE"))
    if mode_hint:
        mode_hint = mode_hint.lower()
    if role is None and mode_hint in ("server", "client"):
        role = mode_hint
    role = (role or "local").lower().replace("-", "_").replace(" ", "_")
    if role not in _ROLE_MODES:
        raise DeploymentError(
            "دور الجهاز غير معروف. استخدم manager أو engineer أو coordinator."
        )
    mode = _ROLE_MODES[role]

    server_host = _parse_host(
        _first_value(
            args.server_host,
            environ.get("EREA_SERVER_HOST"),
            file_config.get("server_host"),
        ),
        DEFAULT_SERVER_HOST,
    )
    port = _parse_port(
        _first_value(
            args.port,
            environ.get("EREA_PORT"),
            file_config.get("port"),
        )
        or DEFAULT_PORT
    )

    if mode == "server":
        listen_host = _parse_host(
            _first_value(
                args.listen_host,
                environ.get("EREA_LISTEN_HOST"),
                file_config.get("listen_host"),
            ),
            "0.0.0.0",
        )
    elif mode == "local":
        listen_host = _parse_host(
            _first_value(
                args.listen_host,
                environ.get("EREA_LISTEN_HOST"),
                file_config.get("listen_host"),
            ),
            "127.0.0.1",
        )
    else:
        # العميل لا يفتح خادماً ولا قاعدة بيانات محلية.
        listen_host = ""

    return {
        "role": role,
        "mode": mode,
        "server_host": server_host,
        "port": port,
        "listen_host": listen_host,
        "config_path": selected_config,
        "server_url": "http://{}:{}/".format(server_host, port),
        "local_url": "http://127.0.0.1:{}/".format(port),
    }


def apply_environment(config, environ=None):
    """نقل الإعداد المقروء إلى متغيرات تُقرأ منها إعدادات Django."""

    if environ is None:
        environ = os.environ
    environ["EREA_DEPLOYMENT_MODE"] = config["mode"]
    environ["EREA_DEVICE_ROLE"] = config["role"]
    environ["EREA_SERVER_HOST"] = config["server_host"]
    environ["EREA_PORT"] = str(config["port"])
    if config["listen_host"]:
        environ["EREA_LISTEN_HOST"] = config["listen_host"]
    else:
        environ.pop("EREA_LISTEN_HOST", None)
    return environ
