import os
import secrets
from pathlib import Path

from .security import protect_data, unprotect_data


SECURITY_DIR = (
    Path(os.environ["LOCALAPPDATA"])
    / "Erea"
    / "security"
)

KEY_FILE = SECURITY_DIR / "database_key.dpapi"


def create_key():
    SECURITY_DIR.mkdir(parents=True, exist_ok=True)

    if KEY_FILE.exists():
        raise FileExistsError(
            "Database key already exists. Refusing to overwrite it."
        )

    key = secrets.token_bytes(32)
    protected_key = protect_data(key)

    with KEY_FILE.open("xb") as file:
        file.write(protected_key)

    return True


def load_key():
    if not KEY_FILE.exists():
        raise FileNotFoundError(
            "Encrypted database key is missing: " + str(KEY_FILE)
        )

    protected_key = KEY_FILE.read_bytes()
    key = unprotect_data(protected_key)

    if len(key) != 32:
        raise ValueError("Invalid database encryption key.")

    return key
