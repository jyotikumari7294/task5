"""OpenWeather REST API client with safe JSON parsing, error handling, and TTL caching."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import os
import time
from typing import Any, Callable

from dotenv import load_dotenv
import requests

CURRENT_WEATHER_URL = "https://api.openweathermap.org/data/2.5/weather"
FORECAST_URL = "https://api.openweathermap.org/data/2.5/forecast"
DEFAULT_TIMEOUT_SECONDS = 10
DEFAULT_CACHE_TTL_SECONDS = 300

_PLACEHOLDER_KEYS = {
    "",
    "your_key_here",
    "your_api_key_here",
    "replace_with_your_key",
}


class WeatherClientError(Exception):
    """Base error raised for user-facing weather lookup failures."""


class MissingApiKeyError(WeatherClientError):
    """Raised when OPENWEATHER_KEY is missing or still set to a placeholder."""


class CityNotFoundError(WeatherClientError):
    """Raised when OpenWeather returns HTTP 404 for a requested city."""


class InvalidApiKeyError(WeatherClientError):
    """Raised when OpenWeather rejects the API key with HTTP 401."""


class NetworkError(WeatherClientError):
    """Raised when a network or timeout error prevents reaching OpenWeather."""


class ApiResponseError(WeatherClientError):
    """Raised for unexpected HTTP status codes or malformed API responses."""


@dataclass(frozen=True)
class CurrentWeather:
    """Normalized current weather metrics for a city."""

    city: str
    country: str
    temperature: float | None
    feels_like: float | None
    humidity: int | float | None
    description: str
    wind_speed: float | None


@dataclass(frozen=True)
class ForecastDay:
    """Representative daily forecast summary extracted from 3-hour forecast slots."""

    date: str
    temperature: float | None
    humidity: int | float | None
    description: str
    wind_speed: float | None


@dataclass(frozen=True)
class WeatherReport:
    """Combined current conditions and multi-day forecast for a city."""

    current: CurrentWeather
    forecast: tuple[ForecastDay, ...]
    units: str = "metric"
    from_cache: bool = False
    forecast_warning: str | None = None


def load_api_key(env_var: str = "OPENWEATHER_KEY", reload_env: bool = True) -> str:
    """Load and validate the OpenWeather API key from environment / .env."""
    if reload_env:
        load_dotenv()

    key = os.getenv(env_var, "").strip()
    if key.lower() in _PLACEHOLDER_KEYS:
        raise MissingApiKeyError(
            "OPENWEATHER_KEY is missing or still set to a placeholder. "
            "Add your real OpenWeather API key to the .env file."
        )
    return key


def _safe_weather_description(payload: dict[str, Any]) -> str:
    """Extract weather[0].description safely without crashing on missing keys."""
    weather_list = payload.get("weather")
    if isinstance(weather_list, list) and weather_list:
        first_item = weather_list[0]
        if isinstance(first_item, dict):
            description = first_item.get("description")
            if isinstance(description, str) and description.strip():
                return description.strip().capitalize()
    return "Unavailable"


def _as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _safe_number(value: Any, *, integer: bool = False) -> int | float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return int(round(value)) if integer else float(value)


def parse_current_weather(payload: dict[str, Any], fallback_city: str = "") -> CurrentWeather:
    """Parse OpenWeather current-weather JSON into a CurrentWeather dataclass."""
    if not isinstance(payload, dict):
        raise ApiResponseError("Unexpected current weather response format from API.")

    main = _as_dict(payload.get("main"))
    wind = _as_dict(payload.get("wind"))
    sys_info = _as_dict(payload.get("sys"))

    city_name = payload.get("name")
    if not isinstance(city_name, str) or not city_name.strip():
        city_name = fallback_city.strip() or "Unknown"

    country = sys_info.get("country")
    country_code = country.strip() if isinstance(country, str) else ""

    return CurrentWeather(
        city=city_name.strip(),
        country=country_code,
        temperature=_safe_number(main.get("temp")),
        feels_like=_safe_number(main.get("feels_like")),
        humidity=_safe_number(main.get("humidity"), integer=True),
        description=_safe_weather_description(payload),
        wind_speed=_safe_number(wind.get("speed")),
    )


def _extract_date_and_hour_distance(entry: dict[str, Any]) -> tuple[str, int] | None:
    """Extract (YYYY-MM-DD, seconds_from_noon) from a forecast entry."""
    dt_txt = entry.get("dt_txt")
    if isinstance(dt_txt, str) and len(dt_txt) >= 10:
        date_part = dt_txt[:10]
        time_part = dt_txt[11:19] if len(dt_txt) >= 19 else "12:00:00"
        try:
            parsed_time = datetime.strptime(time_part, "%H:%M:%S")
            seconds_since_midnight = (
                parsed_time.hour * 3600 + parsed_time.minute * 60 + parsed_time.second
            )
            return date_part, abs(seconds_since_midnight - 12 * 3600)
        except ValueError:
            return date_part, 12 * 3600

    dt_raw = entry.get("dt")
    if isinstance(dt_raw, (int, float)):
        dt_utc = datetime.fromtimestamp(dt_raw, tz=timezone.utc)
        seconds_since_midnight = dt_utc.hour * 3600 + dt_utc.minute * 60 + dt_utc.second
        return dt_utc.strftime("%Y-%m-%d"), abs(seconds_since_midnight - 12 * 3600)

    return None


def parse_forecast(payload: dict[str, Any], max_days: int = 5) -> tuple[ForecastDay, ...]:
    """Select one representative forecast entry per day (closest to 12:00)."""
    if not isinstance(payload, dict):
        raise ApiResponseError("Unexpected forecast response format from API.")

    raw_entries = payload.get("list")
    if not isinstance(raw_entries, list):
        return ()

    chosen_by_date: dict[str, tuple[int, dict[str, Any]]] = {}
    date_order: list[str] = []

    for item in raw_entries:
        if not isinstance(item, dict):
            continue
        parsed_slot = _extract_date_and_hour_distance(item)
        if parsed_slot is None:
            continue
        date_str, distance_from_noon = parsed_slot
        if date_str not in chosen_by_date:
            chosen_by_date[date_str] = (distance_from_noon, item)
            date_order.append(date_str)
        elif distance_from_noon < chosen_by_date[date_str][0]:
            chosen_by_date[date_str] = (distance_from_noon, item)

    summaries: list[ForecastDay] = []
    for date_str in date_order[:max_days]:
        _, item = chosen_by_date[date_str]
        main = _as_dict(item.get("main"))
        wind = _as_dict(item.get("wind"))
        summaries.append(
            ForecastDay(
                date=date_str,
                temperature=_safe_number(main.get("temp")),
                humidity=_safe_number(main.get("humidity"), integer=True),
                description=_safe_weather_description(item),
                wind_speed=_safe_number(wind.get("speed")),
            )
        )
    return tuple(summaries)


def fetch_json(
    url: str,
    city: str,
    api_key: str,
    units: str = "metric",
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
    http_get: Callable[..., requests.Response] | None = None,
) -> dict[str, Any]:
    """Call an OpenWeather endpoint and return parsed JSON or raise WeatherClientError."""
    get_fn = requests.get if http_get is None else http_get
    params = {
        "q": city,
        "appid": api_key,
        "units": units,
    }
    try:
        response = get_fn(url, params=params, timeout=timeout)
    except requests.exceptions.RequestException as exc:
        # Never expose raw exception text because it can contain query params with appid.
        raise NetworkError(
            "Network error while contacting OpenWeather. Check your internet connection and try again."
        ) from exc

    if response.status_code == 404:
        raise CityNotFoundError(f"City '{city}' was not found. Check the spelling and try again.")
    if response.status_code == 401:
        raise InvalidApiKeyError(
            "API key was rejected (HTTP 401). Verify OPENWEATHER_KEY in .env "
            "(new OpenWeather keys can take up to a couple of hours to activate)."
        )
    if response.status_code == 429:
        raise ApiResponseError(
            "OpenWeather rate limit exceeded (HTTP 429). Please wait a moment and try again."
        )
    if response.status_code != 200:
        raise ApiResponseError(f"OpenWeather returned an unexpected error (HTTP {response.status_code}).")

    try:
        data = response.json()
    except ValueError as exc:
        raise ApiResponseError("Received invalid JSON from OpenWeather.") from exc

    if not isinstance(data, dict):
        raise ApiResponseError("Expected a JSON object from OpenWeather.")
    return data


class OpenWeatherClient:
    """High-level OpenWeather client with brief in-memory TTL caching."""

    def __init__(
        self,
        api_key: str | None = None,
        units: str = "metric",
        timeout: int = DEFAULT_TIMEOUT_SECONDS,
        cache_ttl_seconds: int = DEFAULT_CACHE_TTL_SECONDS,
        http_get: Callable[..., requests.Response] | None = None,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self._explicit_api_key = api_key
        self.units = units
        self.timeout = timeout
        self.cache_ttl_seconds = max(0, cache_ttl_seconds)
        self._http_get = http_get
        self._clock = time.monotonic if clock is None else clock
        self._cache: dict[tuple[str, str], tuple[float, WeatherReport]] = {}

    def _resolve_api_key(self) -> str:
        if self._explicit_api_key is not None:
            key = self._explicit_api_key.strip()
            if key.lower() in _PLACEHOLDER_KEYS:
                raise MissingApiKeyError(
                    "OPENWEATHER_KEY is missing or still set to a placeholder. "
                    "Add your real OpenWeather API key to the .env file."
                )
            return key
        return load_api_key()

    def clear_cache(self) -> None:
        """Clear all cached weather entries."""
        self._cache.clear()

    def get_weather_report(self, city: str, use_cache: bool = True) -> WeatherReport:
        """Fetch current weather and 5-day forecast for a city."""
        cleaned_city = city.strip()
        if not cleaned_city:
            raise CityNotFoundError("Please enter a non-empty city name.")

        cache_key = (cleaned_city.casefold(), self.units)
        now = self._clock()
        if use_cache and self.cache_ttl_seconds > 0 and cache_key in self._cache:
            cached_at, cached_report = self._cache[cache_key]
            if (now - cached_at) < self.cache_ttl_seconds:
                return WeatherReport(
                    current=cached_report.current,
                    forecast=cached_report.forecast,
                    units=cached_report.units,
                    from_cache=True,
                    forecast_warning=cached_report.forecast_warning,
                )
            del self._cache[cache_key]

        api_key = self._resolve_api_key()
        current_payload = fetch_json(
            CURRENT_WEATHER_URL,
            cleaned_city,
            api_key=api_key,
            units=self.units,
            timeout=self.timeout,
            http_get=self._http_get,
        )
        current = parse_current_weather(current_payload, fallback_city=cleaned_city)

        forecast: tuple[ForecastDay, ...] = ()
        forecast_warning: str | None = None
        try:
            forecast_payload = fetch_json(
                FORECAST_URL,
                cleaned_city,
                api_key=api_key,
                units=self.units,
                timeout=self.timeout,
                http_get=self._http_get,
            )
            forecast = parse_forecast(forecast_payload, max_days=5)
        except WeatherClientError as exc:
            # Keep current weather usable even if the forecast call fails transiently.
            forecast_warning = str(exc)

        report = WeatherReport(
            current=current,
            forecast=forecast,
            units=self.units,
            from_cache=False,
            forecast_warning=forecast_warning,
        )

        # Cache full responses (skip caching if forecast failed transiently).
        if use_cache and self.cache_ttl_seconds > 0 and forecast_warning is None:
            self._cache[cache_key] = (self._clock(), report)

        return report
