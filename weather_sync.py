"""Sync hourly regional weather for the configured Listening Box site.

Uses Open-Meteo's free forecast API; no API key or extra package required.
Set LATITUDE and LONGITUDE in config.py to the monitoring site coordinates.
"""
import json
from datetime import datetime, timezone
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from config import LATITUDE, LONGITUDE
from database import get_connection
from research_dashboard import init_research_tables

API = "https://api.open-meteo.com/v1/forecast"


def sync_weather():
    if LATITUDE is None or LONGITUDE is None:
        raise SystemExit(
            "Weather is not configured. Set the monitoring site's LATITUDE "
            "and LONGITUDE in config.py first."
        )
    query = urlencode({
        "latitude": LATITUDE,
        "longitude": LONGITUDE,
        "hourly": "temperature_2m,relative_humidity_2m,precipitation,rain,wind_speed_10m,wind_direction_10m,wind_gusts_10m,cloud_cover,surface_pressure,dew_point_2m,weather_code",
        "daily": "sunrise,sunset",
        "past_days": 7,
        "forecast_days": 1,
        "timezone": "auto",
    })
    request = Request(API + "?" + query, headers={"User-Agent": "TheListeningBox/1.0"})
    with urlopen(request, timeout=25) as response:
        payload = json.load(response)

    hourly = payload.get("hourly", {})
    times = hourly.get("time", [])
    daily = payload.get("daily", {})
    daily_times = daily.get("time", [])
    synced_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    init_research_tables()
    inserted = 0
    with get_connection() as conn:
        for i, day in enumerate(daily_times):
            sunrise_values = daily.get("sunrise") or []
            sunset_values = daily.get("sunset") or []
            sunrise = sunrise_values[i] if i < len(sunrise_values) else None
            sunset = sunset_values[i] if i < len(sunset_values) else None
            conn.execute("""
                INSERT INTO daily_sun_times(observed_date, sunrise, sunset, synced_at)
                VALUES(?,?,?,?)
                ON CONFLICT(observed_date) DO UPDATE SET
                  sunrise=excluded.sunrise, sunset=excluded.sunset, synced_at=excluded.synced_at
            """, (day, sunrise, sunset, synced_at))

        for i, observed_at in enumerate(times):
            def value(key):
                values = hourly.get(key) or []
                return values[i] if i < len(values) else None
            conn.execute("""
                INSERT INTO weather_observations(
                  observed_at,temperature_c,relative_humidity,precipitation_mm,
                  wind_speed_kmh,weather_code,synced_at,cloud_cover_pct,wind_direction_deg,
                  wind_gusts_kmh,surface_pressure_hpa,dew_point_c,rain_mm
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(observed_at) DO UPDATE SET
                  temperature_c=excluded.temperature_c,
                  relative_humidity=excluded.relative_humidity,
                  precipitation_mm=excluded.precipitation_mm,
                  wind_speed_kmh=excluded.wind_speed_kmh,
                  weather_code=excluded.weather_code,
                  synced_at=excluded.synced_at,
                  cloud_cover_pct=excluded.cloud_cover_pct,
                  wind_direction_deg=excluded.wind_direction_deg,
                  wind_gusts_kmh=excluded.wind_gusts_kmh,
                  surface_pressure_hpa=excluded.surface_pressure_hpa,
                  dew_point_c=excluded.dew_point_c,
                  rain_mm=excluded.rain_mm
            """, (observed_at, value("temperature_2m"), value("relative_humidity_2m"),
                  value("precipitation"), value("wind_speed_10m"), value("weather_code"), synced_at,
                  value("cloud_cover"), value("wind_direction_10m"), value("wind_gusts_10m"),
                  value("surface_pressure"), value("dew_point_2m"), value("rain")))
            inserted += 1
    print(f"Weather sync complete: {inserted} hourly records saved.")


if __name__ == "__main__":
    sync_weather()
