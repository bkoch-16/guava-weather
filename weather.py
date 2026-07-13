import datetime

import httpx

GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

WEATHER_CODES = {
    0: "clear sky",
    1: "mainly clear",
    2: "partly cloudy",
    3: "overcast",
    45: "fog",
    48: "depositing rime fog",
    51: "light drizzle",
    53: "moderate drizzle",
    55: "dense drizzle",
    56: "light freezing drizzle",
    57: "dense freezing drizzle",
    61: "slight rain",
    63: "moderate rain",
    65: "heavy rain",
    66: "light freezing rain",
    67: "heavy freezing rain",
    71: "slight snowfall",
    73: "moderate snowfall",
    75: "heavy snowfall",
    77: "snow grains",
    80: "slight rain showers",
    81: "moderate rain showers",
    82: "violent rain showers",
    85: "slight snow showers",
    86: "heavy snow showers",
    95: "thunderstorm",
    96: "thunderstorm with slight hail",
    99: "thunderstorm with heavy hail",
}


def search_locations(query: str, count: int = 5) -> list[dict]:
    """Return geocoder matches for a natural-language place query.

    Each match is a dict with at least name, latitude, longitude, and
    usually admin1 and country. Returns an empty list if nothing matches.
    """
    with httpx.Client(timeout=10) as client:
        geo = client.get(GEOCODING_URL, params={"name": query, "count": count})
        geo.raise_for_status()
        return geo.json().get("results") or []


def describe_location(place: dict) -> str:
    """Return a spoken-style label for a geocoder match, e.g. 'Madrid, Spain'."""
    parts = (place["name"], place.get("admin1"), place.get("country"))
    return ", ".join(part for part in parts if part)


def get_forecast(place: dict, time: datetime.datetime) -> str:
    """Return a spoken-style forecast summary for a place at a local time.

    place must have name, latitude, and longitude keys (as returned by
    search_locations). Raises LookupError if the time is outside
    Open-Meteo's forecast range.
    """
    with httpx.Client(timeout=10) as client:
        day = time.date().isoformat()
        forecast = client.get(
            FORECAST_URL,
            params={
                "latitude": place["latitude"],
                "longitude": place["longitude"],
                "hourly": "temperature_2m,precipitation_probability,weather_code",
                "temperature_unit": "fahrenheit",
                "timezone": "auto",
                "start_date": day,
                "end_date": day,
            },
        )
        forecast.raise_for_status()
        hourly = forecast.json()["hourly"]

    # timezone=auto makes hourly["time"] local to the location, matching the
    # caller's requested local time.
    target = time.replace(minute=0, second=0, microsecond=0, tzinfo=None)
    try:
        index = hourly["time"].index(target.isoformat(timespec="minutes"))
    except ValueError:
        raise LookupError(f"No forecast available for {place['name']!r} at {time}")

    description = WEATHER_CODES.get(hourly["weather_code"][index], "unknown conditions")
    temperature = round(hourly["temperature_2m"][index])
    precipitation = hourly["precipitation_probability"][index]
    return (
        f"{description}, around {temperature} degrees Fahrenheit, "
        f"with a {precipitation} percent chance of precipitation "
        f"in {place['name']}"
    )
