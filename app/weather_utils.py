#!/usr/bin/env python3
"""Funzioni condivise per Meteo locale (Open-Meteo) e ciclo Alba-Tramonto offline."""

import json
import math
import subprocess
from datetime import datetime, timedelta
from urllib.parse import urlencode

import i18n

UA = (
    "Mozilla/5.0 (X11; Linux aarch64) "
    "AppleWebKit/537.36 Chrome/156.0.0.0 Safari/537.36"
)

GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

ALLOWED_THEME_MODES = ("dark", "light", "auto")

# Mappatura codici meteo WMO -> (descrizione italiana, icona)
WMO_WEATHER = {
    0: ("Sereno", "clear"),
    1: ("Prevalentemente sereno", "clear"),
    2: ("Parzialmente nuvoloso", "partly-cloudy"),
    3: ("Coperto", "cloudy"),
    45: ("Nebbia", "fog"),
    48: ("Nebbia con brina", "fog"),
    51: ("Pioviggine debole", "rain"),
    53: ("Pioviggine moderata", "rain"),
    55: ("Pioviggine intensa", "rain"),
    56: ("Pioviggine gelata debole", "snow"),
    57: ("Pioviggine gelata intensa", "snow"),
    61: ("Pioggia debole", "rain"),
    63: ("Pioggia moderata", "rain"),
    65: ("Pioggia forte", "rain"),
    66: ("Pioggia gelata debole", "snow"),
    67: ("Pioggia gelata forte", "snow"),
    71: ("Neve debole", "snow"),
    73: ("Neve moderata", "snow"),
    75: ("Neve intensa", "snow"),
    77: ("Granuli di neve", "snow"),
    80: ("Rovesci deboli", "rain"),
    81: ("Rovesci moderati", "rain"),
    82: ("Rovesci violenti", "rain"),
    85: ("Rovesci di neve deboli", "snow"),
    86: ("Rovesci di neve intensi", "snow"),
    95: ("Temporale", "thunder"),
    96: ("Temporale con grandine", "thunder"),
    99: ("Temporale forte con grandine", "thunder"),
}

WIND_DIRECTIONS = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")


def describe_wmo(code, lang=None):
    try:
        key = int(code)
    except (TypeError, ValueError):
        return i18n.t("common.unavailable", lang=lang), "cloudy"
    default_desc, icon = WMO_WEATHER.get(key, ("", "cloudy"))
    localized = i18n.t(f"wmo.{key}", lang=lang)
    if localized == f"wmo.{key}":
        localized = default_desc or i18n.t("wmo.unknown", lang=lang)
    return localized, icon


def wind_direction_label(degrees):
    if degrees is None:
        return None
    try:
        deg = float(degrees) % 360.0
    except (TypeError, ValueError):
        return None
    idx = int((deg + 22.5) // 45.0) % 8
    return WIND_DIRECTIONS[idx]


def format_location_label(name, country="", admin1=""):
    parts = []
    if country:
        parts.append(country)
    if name:
        if admin1 and admin1.casefold() != name.casefold():
            parts.append(f"{name} ({admin1})")
        else:
            parts.append(name)
    return " · ".join(parts) if parts else ""


def resolve_weather_config(config):
    """Risolve la configurazione Meteo dalla sezione `weather` di settings.json."""
    raw = config.get("weather") if isinstance(config, dict) else None
    if not isinstance(raw, dict):
        return {
            "enabled": False,
            "configured": False,
            "has_location": False,
            "name": "",
            "country": "",
            "admin1": "",
            "label": "",
            "latitude": None,
            "longitude": None,
            "interval_minutes": 15,
        }

    enabled = bool(raw.get("enabled", False))
    name = str(raw.get("name") or "").strip()
    country = str(raw.get("country") or "").strip()
    admin1 = str(raw.get("admin1") or "").strip()

    lat = raw.get("latitude")
    lon = raw.get("longitude")
    has_coords = False
    try:
        if lat is not None and lon is not None and lat != "" and lon != "":
            lat = round(float(lat), 4)
            lon = round(float(lon), 4)
            if -90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0:
                has_coords = True
    except (TypeError, ValueError):
        lat = None
        lon = None

    if not has_coords:
        lat = None
        lon = None

    try:
        interval = int(raw.get("interval_minutes", 15))
    except (TypeError, ValueError):
        interval = 15
    interval = max(5, min(120, interval))

    has_location = has_coords and bool(name)
    configured = enabled and has_location

    return {
        "enabled": enabled,
        "configured": configured,
        "has_location": has_location,
        "name": name,
        "country": country,
        "admin1": admin1,
        "label": format_location_label(name, country, admin1),
        "latitude": lat,
        "longitude": lon,
        "interval_minutes": interval,
    }


def validate_weather_payload(payload):
    """Valida il payload POST /api/weather/settings e restituisce il dict da salvare."""
    if not isinstance(payload, dict):
        raise ValueError(i18n.t("errors.json_invalid"))

    enabled = bool(payload.get("enabled", False))
    name = str(payload.get("name") or "").strip()[:80]
    country = str(payload.get("country") or "").strip()[:80]
    admin1 = str(payload.get("admin1") or "").strip()[:80]

    lat_raw = payload.get("latitude")
    lon_raw = payload.get("longitude")
    lat = None
    lon = None

    if lat_raw is not None and lon_raw is not None and str(lat_raw).strip() != "" and str(lon_raw).strip() != "":
        try:
            lat = round(float(lat_raw), 4)
            lon = round(float(lon_raw), 4)
        except (TypeError, ValueError) as error:
            raise ValueError(i18n.t("errors.weather_coords_invalid")) from error
        if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
            raise ValueError(i18n.t("errors.weather_coords_range"))

    if enabled and (not name or lat is None or lon is None):
        raise ValueError(i18n.t("errors.weather_location_required"))

    try:
        interval = int(payload.get("interval_minutes", 15))
    except (TypeError, ValueError) as error:
        raise ValueError(i18n.t("errors.weather_interval_invalid")) from error
    interval = max(5, min(120, interval))

    return {
        "enabled": enabled,
        "name": name,
        "country": country,
        "admin1": admin1,
        "latitude": lat,
        "longitude": lon,
        "interval_minutes": interval,
    }


def resolve_theme_mode(config):
    """Legge la modalità tema configurata ('dark', 'light' o 'auto')."""
    if not isinstance(config, dict):
        return "dark"
    theme = config.get("theme")
    if isinstance(theme, dict):
        mode = str(theme.get("mode", "dark")).strip().lower()
        if mode in ALLOWED_THEME_MODES:
            return mode
    return "dark"


def compute_sun_times(latitude, longitude, now=None):
    """Calcola alba e tramonto locali in Python puro (algoritmo solare NOAA).

    Funziona 100% offline. Restituisce un dizionario con `configured`, `is_day`,
    `sunrise_hm`, `sunset_hm`, `sunrise_iso`, `sunset_iso`, `recommended_theme`.
    """
    current = now if now is not None else datetime.now().astimezone()

    if latitude is None or longitude is None:
        # Fallback pulito in assenza di località: giorno 07:00 - 19:00
        is_day = 7 <= current.hour < 19
        return {
            "configured": False,
            "source": "fallback",
            "is_day": is_day,
            "sunrise_hm": "07:00",
            "sunset_hm": "19:00",
            "sunrise_iso": None,
            "sunset_iso": None,
            "recommended_theme": "light" if is_day else "dark",
        }

    tz_offset_hours = (current.utcoffset() or timedelta(0)).total_seconds() / 3600.0
    day_of_year = current.timetuple().tm_yday

    # Angolo frazionario dell'anno in radianti (mezzogiorno locale)
    gamma = (2.0 * math.pi / 365.0) * (day_of_year - 1)

    # Equazione del tempo (minuti) e declinazione solare (radianti)
    eqtime = 229.18 * (
        0.000075
        + 0.001868 * math.cos(gamma)
        - 0.032077 * math.sin(gamma)
        - 0.014615 * math.cos(2.0 * gamma)
        - 0.040849 * math.sin(2.0 * gamma)
    )
    decl = (
        0.006918
        - 0.399912 * math.cos(gamma)
        + 0.070257 * math.sin(gamma)
        - 0.006758 * math.cos(2.0 * gamma)
        + 0.000907 * math.sin(2.0 * gamma)
        - 0.002697 * math.cos(3.0 * gamma)
        + 0.001480 * math.sin(3.0 * gamma)
    )

    lat_rad = math.radians(latitude)
    zenith_rad = math.radians(90.833)  # Alba/tramonto civili con rifrazione atmosferica
    cos_ha = (
        math.cos(zenith_rad) / (math.cos(lat_rad) * math.cos(decl))
        - math.tan(lat_rad) * math.tan(decl)
    )

    # Gestione latitudini polari (sole di mezzanotte o notte polare)
    if cos_ha > 1.0:
        return {
            "configured": True,
            "source": "astronomical",
            "is_day": False,
            "sunrise_hm": None,
            "sunset_hm": None,
            "sunrise_iso": None,
            "sunset_iso": None,
            "recommended_theme": "dark",
        }
    if cos_ha < -1.0:
        return {
            "configured": True,
            "source": "astronomical",
            "is_day": True,
            "sunrise_hm": None,
            "sunset_hm": None,
            "sunrise_iso": None,
            "sunset_iso": None,
            "recommended_theme": "light",
        }

    ha_deg = math.degrees(math.acos(cos_ha))
    solar_noon_min = 720.0 - 4.0 * longitude - eqtime + tz_offset_hours * 60.0
    sunrise_min = solar_noon_min - ha_deg * 4.0
    sunset_min = solar_noon_min + ha_deg * 4.0

    day_start = current.replace(hour=0, minute=0, second=0, microsecond=0)
    sunrise_dt = day_start + timedelta(minutes=round(sunrise_min))
    sunset_dt = day_start + timedelta(minutes=round(sunset_min))

    is_day = sunrise_dt <= current < sunset_dt

    return {
        "configured": True,
        "source": "astronomical",
        "is_day": is_day,
        "sunrise_hm": sunrise_dt.strftime("%H:%M"),
        "sunset_hm": sunset_dt.strftime("%H:%M"),
        "sunrise_iso": sunrise_dt.isoformat(timespec="minutes"),
        "sunset_iso": sunset_dt.isoformat(timespec="minutes"),
        "recommended_theme": "light" if is_day else "dark",
    }


def resolve_effective_theme(config, now=None):
    """Restituisce stato completo tema (mode, effective, sun)."""
    mode = resolve_theme_mode(config)
    weather = resolve_weather_config(config)
    sun = compute_sun_times(weather["latitude"], weather["longitude"], now=now)
    effective = sun["recommended_theme"] if mode == "auto" else mode
    return {
        "mode": mode,
        "effective": effective,
        "sun": sun,
    }


def _curl_json(url, timeout=10):
    result = subprocess.run(
        [
            "curl", "-4", "-fsS",
            "--max-time", str(timeout),
            "-A", UA,
            url,
        ],
        capture_output=True,
        text=True,
        timeout=timeout + 2,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or i18n.t("errors.weather_fetch_failed"))
    return json.loads(result.stdout)


def search_locations(query, count=8, language=None):
    """Cerca località nel mondo tramite Open-Meteo Geocoding API nella lingua attiva."""
    cleaned = str(query or "").strip()
    if len(cleaned) < 2:
        raise ValueError(i18n.t("errors.weather_search_short"))

    lang_param = (language or i18n.get_active_language() or "en").split("-")[0].lower()
    params = urlencode({
        "name": cleaned,
        "count": max(1, min(15, int(count))),
        "language": lang_param,
        "format": "json",
    })
    raw = _curl_json(f"{GEOCODING_URL}?{params}", timeout=10)
    items = []
    seen = set()

    for entry in raw.get("results") or []:
        name = str(entry.get("name") or "").strip()
        country = str(entry.get("country") or "").strip()
        admin1 = str(entry.get("admin1") or "").strip()
        lat = entry.get("latitude")
        lon = entry.get("longitude")
        if not name or lat is None or lon is None:
            continue
        lat_r = round(float(lat), 4)
        lon_r = round(float(lon), 4)
        dedup_key = (name.casefold(), country.casefold(), admin1.casefold())
        if dedup_key in seen:
            continue
        seen.add(dedup_key)
        items.append({
            "name": name,
            "country": country,
            "country_code": str(entry.get("country_code") or "").upper(),
            "admin1": admin1,
            "label": format_location_label(name, country, admin1),
            "latitude": lat_r,
            "longitude": lon_r,
            "timezone": entry.get("timezone") or "",
        })

    return items


def fetch_weather_data(weather_cfg, now=None):
    """Scarica meteo attuale, prossime 12 ore e prossimi 5 giorni da Open-Meteo."""
    params = urlencode({
        "latitude": weather_cfg["latitude"],
        "longitude": weather_cfg["longitude"],
        "current": ",".join([
            "temperature_2m",
            "relative_humidity_2m",
            "apparent_temperature",
            "is_day",
            "precipitation",
            "weather_code",
            "pressure_msl",
            "wind_speed_10m",
            "wind_direction_10m",
        ]),
        "hourly": "temperature_2m,precipitation_probability,weather_code,is_day",
        "daily": ",".join([
            "weather_code",
            "temperature_2m_max",
            "temperature_2m_min",
            "sunrise",
            "sunset",
            "precipitation_probability_max",
        ]),
        "timezone": "auto",
        "forecast_days": 6,
    })

    raw = _curl_json(f"{FORECAST_URL}?{params}", timeout=10)
    current_dt = now if now is not None else datetime.now().astimezone()

    cur = raw.get("current") or {}
    cur_code = cur.get("weather_code")
    cur_desc, cur_icon = describe_wmo(cur_code)
    wind_deg = cur.get("wind_direction_10m")

    # Prossime 12 ore dall'ora corrente
    hourly_raw = raw.get("hourly") or {}
    h_times = hourly_raw.get("time") or []
    h_temps = hourly_raw.get("temperature_2m") or []
    h_probs = hourly_raw.get("precipitation_probability") or []
    h_codes = hourly_raw.get("weather_code") or []
    h_is_day = hourly_raw.get("is_day") or []

    now_hour_key = current_dt.strftime("%Y-%m-%dT%H:00")
    hourly = []
    for idx, ts in enumerate(h_times):
        if ts < now_hour_key:
            continue
        code = h_codes[idx] if idx < len(h_codes) else None
        desc, icon = describe_wmo(code)
        hourly.append({
            "time": ts,
            "hour": ts[11:16] if len(ts) >= 16 else ts,
            "temperature_c": round(float(h_temps[idx]), 1) if idx < len(h_temps) and h_temps[idx] is not None else None,
            "precipitation_prob": int(h_probs[idx]) if idx < len(h_probs) and h_probs[idx] is not None else None,
            "weather_code": code,
            "icon": icon,
            "description": desc,
            "is_day": bool(h_is_day[idx]) if idx < len(h_is_day) else True,
        })
        if len(hourly) >= 12:
            break

    # Prossimi 5 giorni (incluso oggi)
    daily_raw = raw.get("daily") or {}
    d_dates = daily_raw.get("time") or []
    d_codes = daily_raw.get("weather_code") or []
    d_max = daily_raw.get("temperature_2m_max") or []
    d_min = daily_raw.get("temperature_2m_min") or []
    d_prob = daily_raw.get("precipitation_probability_max") or []
    d_sunrise = daily_raw.get("sunrise") or []
    d_sunset = daily_raw.get("sunset") or []

    daily = []
    for idx, day_str in enumerate(d_dates[:5]):
        code = d_codes[idx] if idx < len(d_codes) else None
        desc, icon = describe_wmo(code)
        sr = d_sunrise[idx] if idx < len(d_sunrise) else None
        ss = d_sunset[idx] if idx < len(d_sunset) else None
        daily.append({
            "date": day_str,
            "temp_min_c": round(float(d_min[idx]), 1) if idx < len(d_min) and d_min[idx] is not None else None,
            "temp_max_c": round(float(d_max[idx]), 1) if idx < len(d_max) and d_max[idx] is not None else None,
            "precipitation_prob": int(d_prob[idx]) if idx < len(d_prob) and d_prob[idx] is not None else None,
            "sunrise_hm": sr[11:16] if isinstance(sr, str) and len(sr) >= 16 else None,
            "sunset_hm": ss[11:16] if isinstance(ss, str) and len(ss) >= 16 else None,
            "weather_code": code,
            "icon": icon,
            "description": desc,
        })

    sun = compute_sun_times(weather_cfg["latitude"], weather_cfg["longitude"], now=current_dt)
    # Se Open-Meteo fornisce alba/tramonto per oggi nel fuso locale della città, li includiamo come riferimento
    if daily and daily[0].get("sunrise_hm") and daily[0].get("sunset_hm"):
        sun["sunrise_hm"] = daily[0]["sunrise_hm"]
        sun["sunset_hm"] = daily[0]["sunset_hm"]

    return {
        "enabled": True,
        "configured": True,
        "available": True,
        "fetched_at": current_dt.isoformat(timespec="seconds"),
        "location": {
            "name": weather_cfg["name"],
            "country": weather_cfg["country"],
            "admin1": weather_cfg["admin1"],
            "label": weather_cfg["label"],
            "latitude": weather_cfg["latitude"],
            "longitude": weather_cfg["longitude"],
        },
        "current": {
            "temperature_c": round(float(cur["temperature_2m"]), 1) if cur.get("temperature_2m") is not None else None,
            "apparent_c": round(float(cur["apparent_temperature"]), 1) if cur.get("apparent_temperature") is not None else None,
            "humidity_percent": int(cur["relative_humidity_2m"]) if cur.get("relative_humidity_2m") is not None else None,
            "pressure_hpa": round(float(cur["pressure_msl"]), 1) if cur.get("pressure_msl") is not None else None,
            "precipitation_mm": round(float(cur["precipitation"]), 1) if cur.get("precipitation") is not None else None,
            "wind_kmh": round(float(cur["wind_speed_10m"]), 1) if cur.get("wind_speed_10m") is not None else None,
            "wind_direction": wind_direction_label(wind_deg),
            "weather_code": cur_code,
            "description": cur_desc,
            "icon": cur_icon,
            "is_day": bool(cur.get("is_day", 1)),
            "temp_min_c": daily[0]["temp_min_c"] if daily else None,
            "temp_max_c": daily[0]["temp_max_c"] if daily else None,
        },
        "sun": sun,
        "hourly": hourly,
        "daily": daily,
    }
