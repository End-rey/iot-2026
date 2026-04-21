from __future__ import annotations

import json
import logging
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Any

import paho.mqtt.client as mqtt

from .config import settings
from .db import NormalizedReading, insert_reading

logger = logging.getLogger(__name__)


def _parse_datetime(value: Any) -> datetime:
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(float(value), tz=timezone.utc)
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return datetime.now(timezone.utc)
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        try:
            return datetime.fromisoformat(text)
        except ValueError:
            return datetime.now(timezone.utc)
    return datetime.now(timezone.utc)


def _extract_qingping_sensor_payload(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {}

    sensor_data = payload.get("sensorData")
    if not isinstance(sensor_data, list) or not sensor_data:
        return {}

    first_item = sensor_data[0]
    if not isinstance(first_item, dict):
        return {}

    extracted: dict[str, Any] = {}
    for key, value in first_item.items():
        if isinstance(value, dict) and "value" in value:
            extracted[key] = value["value"]
        else:
            extracted[key] = value

    if "timestamp" not in extracted and "timestamp" in payload:
        extracted["timestamp"] = payload["timestamp"]
    if "mac" not in extracted and "mac" in payload:
        extracted["mac"] = payload["mac"]

    return extracted


def _flatten(data: Any, prefix: str = "") -> dict[str, Any]:
    flat: dict[str, Any] = {}
    if isinstance(data, dict):
        for key, value in data.items():
            next_prefix = f"{prefix}.{key}" if prefix else str(key)
            flat.update(_flatten(value, next_prefix))
    elif isinstance(data, list):
        for index, value in enumerate(data):
            next_prefix = f"{prefix}[{index}]"
            flat.update(_flatten(value, next_prefix))
    else:
        flat[prefix.lower()] = data
    return flat


def _coerce_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        stripped = value.strip().replace(",", ".")
        try:
            return float(stripped)
        except ValueError:
            return None
    return None


def _first_value(flat: dict[str, Any], *aliases: str) -> float | None:
    normalized_aliases = {alias.lower() for alias in aliases}
    for key, value in flat.items():
        leaf = key.split(".")[-1]
        if leaf in normalized_aliases or key in normalized_aliases:
            number = _coerce_float(value)
            if number is not None:
                return number
    return None


def _device_id_from_payload(payload: Any, topic: str) -> str:
    if isinstance(payload, dict):
        for alias in ("device_id", "deviceid", "mac", "sn", "serial_number"):
            value = payload.get(alias)
            if isinstance(value, str) and value.strip():
                return value.strip()
    topic_parts = [part for part in topic.split("/") if part and part != "#"]
    if topic_parts:
        return topic_parts[-1]
    return settings.default_device_id


def normalize_payload(payload: Any, topic: str) -> NormalizedReading:
    if isinstance(payload, list):
        payload_dict: Any = {"measurements": payload}
    else:
        payload_dict = payload

    qingping_payload = _extract_qingping_sensor_payload(payload_dict)
    flat = _flatten(payload_dict)
    if qingping_payload:
        flat.update(_flatten(qingping_payload))

    ts_value = None
    timestamp_sources: list[dict[str, Any]] = []
    if isinstance(payload_dict, dict):
        timestamp_sources.append(payload_dict)
    if qingping_payload:
        timestamp_sources.insert(0, qingping_payload)

    for source in timestamp_sources:
        for ts_key in ("timestamp", "ts", "time", "datetime", "created_at"):
            if ts_key in source:
                ts_value = source[ts_key]
                break
        if ts_value is not None:
            break

    return NormalizedReading(
        device_id=_device_id_from_payload(payload_dict, topic),
        ts=_parse_datetime(ts_value),
        temperature_c=_first_value(flat, "temperature", "temperature_c", "temp", "temp_c"),
        humidity_percent=_first_value(flat, "humidity", "humidity_percent", "rh"),
        co2_ppm=_first_value(flat, "co2", "co2_ppm"),
        pm25_ugm3=_first_value(flat, "pm25", "pm2_5", "pm2.5", "pm25_ugm3"),
        pm10_ugm3=_first_value(flat, "pm10", "pm10_ugm3"),
        tvoc_ppb=_first_value(flat, "tvoc", "tvoc_index", "etvoc", "tvoc_ppb"),
        noise_db=_first_value(flat, "noise", "noise_db", "sound"),
        raw_payload=payload_dict,
    )


class MqttIngestService:
    def __init__(self) -> None:
        self.client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id=settings.mqtt_client_id,
        )
        if settings.mqtt_username:
            self.client.username_pw_set(settings.mqtt_username, settings.mqtt_password)
        if settings.mqtt_use_tls:
            self.client.tls_set()

        self.client.on_connect = self._on_connect
        self.client.on_message = self._on_message
        self.client.on_disconnect = self._on_disconnect

    def start(self) -> None:
        if not settings.mqtt_enabled:
            logger.info("MQTT ingest disabled by configuration")
            return
        logger.info(
            "Connecting to MQTT broker %s:%s topic=%s",
            settings.mqtt_host,
            settings.mqtt_port,
            settings.mqtt_topic,
        )
        self.client.connect_async(
            settings.mqtt_host,
            settings.mqtt_port,
            settings.mqtt_keepalive,
        )
        self.client.loop_start()

    def stop(self) -> None:
        self.client.loop_stop()
        self.client.disconnect()

    def _on_connect(
        self,
        client: mqtt.Client,
        userdata: Any,
        flags: mqtt.ConnectFlags,
        reason_code: mqtt.ReasonCode,
        properties: mqtt.Properties | None,
    ) -> None:
        if reason_code != 0:
            logger.error("MQTT connection failed: %s", reason_code)
            return
        logger.info("Connected to MQTT broker, subscribing to %s", settings.mqtt_topic)
        client.subscribe(settings.mqtt_topic)

    def _on_disconnect(
        self,
        client: mqtt.Client,
        userdata: Any,
        disconnect_flags: mqtt.DisconnectFlags,
        reason_code: mqtt.ReasonCode,
        properties: mqtt.Properties | None,
    ) -> None:
        logger.warning("MQTT disconnected: %s", reason_code)

    def _on_message(
        self,
        client: mqtt.Client,
        userdata: Any,
        message: mqtt.MQTTMessage,
    ) -> None:
        try:
            payload = json.loads(message.payload.decode("utf-8"))
        except json.JSONDecodeError:
            logger.warning("Skipping non-JSON payload from topic %s", message.topic)
            return

        reading = normalize_payload(payload, message.topic)
        row_id = insert_reading(reading)
        logger.info(
            "Stored reading #%s from %s: %s",
            row_id,
            reading.device_id,
            {
                "temperature_c": reading.temperature_c,
                "humidity_percent": reading.humidity_percent,
                "co2_ppm": reading.co2_ppm,
                "pm25_ugm3": reading.pm25_ugm3,
                "pm10_ugm3": reading.pm10_ugm3,
                "tvoc_ppb": reading.tvoc_ppb,
                "noise_db": reading.noise_db,
            },
        )
