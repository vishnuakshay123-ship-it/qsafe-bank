"""The app's settings, read from environment variables.

Docker Compose sets these variables (see compose.yaml at the repository root).
Passwords and keys never go in environment variables, because those show up in
`docker inspect` and in crash reports. The app reads them from secret files.
"""

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    db_host: str
    db_port: int
    db_name: str
    db_user: str
    db_password_file: Path
    token_key_file: Path
    transfer_key_file: Path
    statement_key_file: Path
    statement_cert_file: Path
    audit_key_file: Path
    ca_cert_file: Path
    data_key_file: Path

    def db_password(self) -> str:
        """Read the database password from its secret file."""
        return self.db_password_file.read_text(encoding="utf-8").strip()


def load_settings() -> Settings:
    """Collect the settings. The defaults match compose.yaml."""
    return Settings(
        db_host=os.environ.get("DB_HOST", "localhost"),
        db_port=int(os.environ.get("DB_PORT", "5432")),
        db_name=os.environ.get("DB_NAME", "qsafe"),
        db_user=os.environ.get("DB_USER", "qsafe_app"),
        db_password_file=Path(os.environ.get("DB_PASSWORD_FILE", "/run/secrets/db_password")),
        token_key_file=Path(os.environ.get("TOKEN_KEY_FILE", "/run/secrets/token_key")),
        transfer_key_file=Path(os.environ.get("TRANSFER_KEY_FILE", "/run/secrets/transfer_key")),
        statement_key_file=Path(os.environ.get("STATEMENT_KEY_FILE", "/run/secrets/statement_key")),
        statement_cert_file=Path(os.environ.get("STATEMENT_CERT_FILE", "/statement_cert")),
        audit_key_file=Path(os.environ.get("AUDIT_KEY_FILE", "/run/secrets/audit_key")),
        ca_cert_file=Path(os.environ.get("CA_CERT_FILE", "/ca_cert")),
        data_key_file=Path(os.environ.get("DATA_KEY_FILE", "/run/secrets/data_key")),
    )
