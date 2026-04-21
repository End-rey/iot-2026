from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from .config import settings
from .db import NormalizedReading, get_recent_readings, get_summary, get_timeseries, init_db, insert_reading
from .mqtt_ingest import MqttIngestService

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

templates = Jinja2Templates(directory="templates")
mqtt_ingest = MqttIngestService()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    mqtt_ingest.start()
    try:
        yield
    finally:
        mqtt_ingest.stop()


app = FastAPI(title=settings.app_title, lifespan=lifespan)


def _status_label(summary: dict[str, Any]) -> str:
    latest = summary.get("latest")
    if not latest:
        return "Нет данных"
    if latest.get("co2_ppm") and latest["co2_ppm"] > 1000:
        return "Душно"
    if latest.get("humidity_percent") and latest["humidity_percent"] < 35:
        return "Сухой воздух"
    if latest.get("pm25_ugm3") and latest["pm25_ugm3"] > 25:
        return "Плохое качество воздуха"
    return "Норма"


@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request) -> HTMLResponse:
    summary = get_summary()
    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "title": settings.app_title,
            "summary": summary,
            "status_label": _status_label(summary),
        },
    )


@app.get("/health")
async def health() -> dict[str, Any]:
    summary = get_summary()
    return {
        "status": "ok",
        "mqtt_enabled": settings.mqtt_enabled,
        "total_readings": summary["total_readings"],
    }


@app.get("/api/summary")
async def api_summary(device_id: str | None = None) -> dict[str, Any]:
    summary = get_summary(device_id=device_id)
    summary["status_label"] = _status_label(summary)
    return summary


@app.get("/api/readings")
async def api_readings(
    limit: int = Query(100, ge=1, le=1000),
    device_id: str | None = None,
) -> list[dict[str, Any]]:
    return get_recent_readings(limit=limit, device_id=device_id)


@app.get("/api/timeseries")
async def api_timeseries(
    hours: int = Query(24, ge=1, le=168),
    device_id: str | None = None,
) -> list[dict[str, Any]]:
    return get_timeseries(hours=hours, device_id=device_id)


@app.post("/api/debug/ingest")
async def api_debug_ingest(payload: dict[str, Any]) -> dict[str, Any]:
    reading = NormalizedReading(
        device_id=str(payload.get("device_id", settings.default_device_id)),
        ts=datetime.now(timezone.utc),
        temperature_c=payload.get("temperature_c"),
        humidity_percent=payload.get("humidity_percent"),
        co2_ppm=payload.get("co2_ppm"),
        pm25_ugm3=payload.get("pm25_ugm3"),
        pm10_ugm3=payload.get("pm10_ugm3"),
        tvoc_ppb=payload.get("tvoc_ppb"),
        noise_db=payload.get("noise_db"),
        raw_payload=payload,
    )
    row_id = insert_reading(reading)
    return {"status": "stored", "id": row_id}
