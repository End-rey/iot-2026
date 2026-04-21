from __future__ import annotations

import json
import os
from datetime import datetime, timezone

import paho.mqtt.client as mqtt


def main() -> None:
    host = os.getenv("MQTT_HOST", "127.0.0.1")
    port = int(os.getenv("MQTT_PORT", "1883"))
    topic = os.getenv("MQTT_TOPIC", "qingping/cgs2/demo")

    payload = {
        "device_id": "CGS2-DEMO",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "temperature": 23.1,
        "humidity": 41.7,
        "co2": 765,
        "pm25": 7.2,
        "pm10": 10.8,
        "tvoc": 91,
        "noise": 34.0,
    }

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.connect(host, port, 60)
    message = json.dumps(payload, ensure_ascii=False)
    result = client.publish(topic, message)
    result.wait_for_publish()
    client.disconnect()

    print(f"Published sample payload to {host}:{port} topic={topic}")
    print(message)


if __name__ == "__main__":
    main()
