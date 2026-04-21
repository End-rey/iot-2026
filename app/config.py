from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _load_env_file() -> None:
    env_path = Path(".env")
    if not env_path.exists():
        return

    for line in env_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


def _get_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


_load_env_file()


@dataclass(frozen=True)
class Settings:
    app_title: str = os.getenv("APP_TITLE", "Qingping CGS2 Monitor")
    app_host: str = os.getenv("APP_HOST", "127.0.0.1")
    app_port: int = int(os.getenv("APP_PORT", "8000"))
    db_path: Path = Path(os.getenv("DB_PATH", "./data/air_monitor.db"))
    mqtt_enabled: bool = _get_bool("MQTT_ENABLED", True)
    mqtt_host: str = os.getenv("MQTT_HOST", "127.0.0.1")
    mqtt_port: int = int(os.getenv("MQTT_PORT", "1883"))
    mqtt_username: str = os.getenv("MQTT_USERNAME", "")
    mqtt_password: str = os.getenv("MQTT_PASSWORD", "")
    mqtt_topic: str = os.getenv("MQTT_TOPIC", "qingping/#")
    mqtt_client_id: str = os.getenv("MQTT_CLIENT_ID", "qingping-course-project")
    mqtt_keepalive: int = int(os.getenv("MQTT_KEEPALIVE", "60"))
    mqtt_use_tls: bool = _get_bool("MQTT_USE_TLS", False)
    default_device_id: str = os.getenv("DEFAULT_DEVICE_ID", "CGS2")


settings = Settings()

