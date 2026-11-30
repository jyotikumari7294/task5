"""Comprehensive unit tests for the OpenWeather Live Weather App."""

from __future__ import annotations

import io
import os
import tkinter as tk
import unittest
from unittest.mock import patch

import requests

from formatting import format_weather_report
from gui import WeatherAppGUI
import main as cli_main
from weather_client import (
    CURRENT_WEATHER_URL,
    FORECAST_URL,
    ApiResponseError,
    CityNotFoundError,
    InvalidApiKeyError,
    MissingApiKeyError,
    NetworkError,
    OpenWeatherClient,
    fetch_json,
    load_api_key,
    parse_current_weather,
    parse_forecast,
)


class FakeResponse:
    """Minimal mock of requests.Response for unit tests."""

    def __init__(self, status_code: int, payload: object = None, json_error: bool = False) -> None:
        self.status_code = status_code
        self._payload = payload
        self._json_error = json_error

    def json(self) -> object:
        if self._json_error:
            raise ValueError("Invalid JSON")
        return self._payload


def _make_current_payload(
    city: str,
    country: str,
    temp: float,
    humidity: int,
    description: str,
    wind_speed: float,
    feels_like: float | None = None,
) -> dict:
    return {
        "name": city,
        "sys": {"country": country},
        "main": {
            "temp": temp,
            "feels_like": temp - 1.0 if feels_like is None else feels_like,
            "humidity": humidity,
        },
        "weather": [{"description": description}],
        "wind": {"speed": wind_speed},
    }


def _make_forecast_payload(base_temp: float) -> dict:
    return {
        "list": [
            {
                "dt_txt": "2026-12-01 06:00:00",
                "main": {"temp": base_temp - 2, "humidity": 70},
                "weather": [{"description": "morning mist"}],
                "wind": {"speed": 2.1},
            },
            {
                "dt_txt": "2026-12-01 12:00:00",
                "main": {"temp": base_temp, "humidity": 60},
                "weather": [{"description": "clear sky"}],
                "wind": {"speed": 3.4},
            },
            {
                "dt_txt": "2026-12-02 12:00:00",
                "main": {"temp": base_temp + 1.5, "humidity": 55},
                "weather": [{"description": "few clouds"}],
                "wind": {"speed": 4.0},
            },
            {
                "dt_txt": "2026-12-03 15:00:00",
                "main": {"temp": base_temp - 0.5, "humidity": 78},
                "weather": [{"description": "light rain"}],
                "wind": {"speed": 5.2},
            },
            {
                "dt_txt": "2026-12-04 12:00:00",
                "main": {"temp": base_temp + 2.0, "humidity": 50},
                "weather": [{"description": "scattered clouds"}],
                "wind": {"speed": 2.9},
            },
            {
                "dt_txt": "2026-12-05 12:00:00",
                "main": {"temp": base_temp + 3.0, "humidity": 48},
                "weather": [{"description": "sunny"}],
                "wind": {"speed": 2.4},
            },
            # Sixth day should be truncated by max_days=5
            {
                "dt_txt": "2026-12-06 12:00:00",
                "main": {"temp": base_temp + 4.0, "humidity": 45},
                "weather": [{"description": "hot"}],
                "wind": {"speed": 1.8},
            },
        ]
    }


class TestWeatherClient(unittest.TestCase):
    def test_load_api_key_validation(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(MissingApiKeyError):
                load_api_key(reload_env=False)

        with patch.dict(os.environ, {"OPENWEATHER_KEY": "your_key_here"}, clear=True):
            with self.assertRaises(MissingApiKeyError):
                load_api_key(reload_env=False)

        with patch.dict(os.environ, {"OPENWEATHER_KEY": "  valid_secret_key  "}, clear=True):
            self.assertEqual(load_api_key(reload_env=False), "valid_secret_key")

    def test_fetch_json_passes_expected_params_and_timeout(self) -> None:
        captured: dict = {}

        def fake_get(url: str, params: dict, timeout: int) -> FakeResponse:
            captured["url"] = url
            captured["params"] = params
            captured["timeout"] = timeout
            return FakeResponse(200, {"ok": True})

        result = fetch_json(
            CURRENT_WEATHER_URL,
            "London",
            api_key="test_key",
            units="metric",
            timeout=10,
            http_get=fake_get,
        )
        self.assertEqual(result, {"ok": True})
        self.assertEqual(captured["url"], CURRENT_WEATHER_URL)
        self.assertEqual(captured["params"], {"q": "London", "appid": "test_key", "units": "metric"})
        self.assertEqual(captured["timeout"], 10)

    def test_fetch_json_error_handling_and_secret_sanitization(self) -> None:
        with self.assertRaises(CityNotFoundError):
            fetch_json(
                CURRENT_WEATHER_URL,
                "Atlantis",
                api_key="secret",
                http_get=lambda *a, **kw: FakeResponse(404),
            )

        with self.assertRaises(InvalidApiKeyError):
            fetch_json(
                CURRENT_WEATHER_URL,
                "London",
                api_key="bad_key",
                http_get=lambda *a, **kw: FakeResponse(401),
            )

        with self.assertRaises(ApiResponseError):
            fetch_json(
                CURRENT_WEATHER_URL,
                "London",
                api_key="secret",
                http_get=lambda *a, **kw: FakeResponse(429),
            )

        with self.assertRaises(ApiResponseError):
            fetch_json(
                CURRENT_WEATHER_URL,
                "London",
                api_key="secret",
                http_get=lambda *a, **kw: FakeResponse(503),
            )

        with self.assertRaises(ApiResponseError):
            fetch_json(
                CURRENT_WEATHER_URL,
                "London",
                api_key="secret",
                http_get=lambda *a, **kw: FakeResponse(200, json_error=True),
            )

        def failing_get(*args, **kwargs):
            raise requests.exceptions.ConnectionError(
                "Connection failed for https://api.openweathermap.org/data/2.5/weather?appid=SUPER_SECRET_123"
            )

        with self.assertRaises(NetworkError) as ctx:
            fetch_json(CURRENT_WEATHER_URL, "London", api_key="SUPER_SECRET_123", http_get=failing_get)
        self.assertNotIn("SUPER_SECRET_123", str(ctx.exception))

    def test_parse_current_weather_missing_fields_does_not_crash(self) -> None:
        parsed = parse_current_weather({}, fallback_city="Paris")
        self.assertEqual(parsed.city, "Paris")
        self.assertEqual(parsed.country, "")
        self.assertIsNone(parsed.temperature)
        self.assertIsNone(parsed.humidity)
        self.assertEqual(parsed.description, "Unavailable")
        self.assertIsNone(parsed.wind_speed)

    def test_parse_forecast_picks_midday_and_handles_dt_fallback(self) -> None:
        payload = _make_forecast_payload(18.0)
        days = parse_forecast(payload, max_days=5)
        self.assertEqual(len(days), 5)
        self.assertEqual(days[0].date, "2026-12-01")
        self.assertEqual(days[0].description, "Clear sky")
        self.assertEqual(days[0].temperature, 18.0)
        self.assertEqual(days[2].date, "2026-12-03")
        self.assertEqual(days[2].description, "Light rain")

        # Fallback using UTC unix timestamp without dt_txt
        ts_payload = {
            "list": [
                {
                    "dt": 1796126400,  # 2026-12-01 12:00:00 UTC
                    "main": {"temp": 12.5, "humidity": 65},
                    "weather": [{"description": "overcast clouds"}],
                    "wind": {"speed": 4.2},
                }
            ]
        }
        ts_days = parse_forecast(ts_payload)
        self.assertEqual(len(ts_days), 1)
        self.assertEqual(ts_days[0].date, "2026-12-01")
        self.assertEqual(ts_days[0].description, "Overcast clouds")

    def test_five_distinct_cities_end_to_end_client_and_formatting(self) -> None:
        city_fixtures = {
            "London": ("GB", 11.4, 81, "light rain", 5.6),
            "Tokyo": ("JP", 16.2, 58, "clear sky", 3.1),
            "New York": ("US", 8.9, 64, "scattered clouds", 6.2),
            "Mumbai": ("IN", 30.5, 72, "haze", 4.4),
            "Sydney": ("AU", 23.7, 52, "few clouds", 7.0),
        }

        def fake_get(url: str, params: dict, timeout: int) -> FakeResponse:
            city = params["q"]
            if city not in city_fixtures:
                return FakeResponse(404)
            country, temp, humidity, desc, wind = city_fixtures[city]
            if url == CURRENT_WEATHER_URL:
                return FakeResponse(
                    200,
                    _make_current_payload(city, country, temp, humidity, desc, wind),
                )
            if url == FORECAST_URL:
                return FakeResponse(200, _make_forecast_payload(temp))
            return FakeResponse(404)

        client = OpenWeatherClient(api_key="valid_test_key", http_get=fake_get)
        for city, (country, temp, humidity, desc, _wind) in city_fixtures.items():
            report = client.get_weather_report(city)
            self.assertEqual(report.current.city, city)
            self.assertEqual(report.current.country, country)
            self.assertEqual(report.current.temperature, temp)
            self.assertEqual(report.current.humidity, humidity)
            self.assertEqual(report.current.description, desc.capitalize())
            self.assertEqual(len(report.forecast), 5)

            rendered = format_weather_report(report)
            self.assertIn(f"{city}, {country}", rendered)
            self.assertIn(f"{temp:.1f} °C", rendered)
            self.assertIn(f"{humidity}%", rendered)
            self.assertIn("5-Day Forecast:", rendered)

    def test_ttl_cache_hits_expires_and_bypasses(self) -> None:
        call_count = 0
        now = [100.0]

        def fake_get(url: str, params: dict, timeout: int) -> FakeResponse:
            nonlocal call_count
            call_count += 1
            if url == CURRENT_WEATHER_URL:
                return FakeResponse(200, _make_current_payload("London", "GB", 14.0, 75, "cloudy", 4.1))
            return FakeResponse(200, _make_forecast_payload(14.0))

        client = OpenWeatherClient(
            api_key="valid_test_key",
            cache_ttl_seconds=300,
            http_get=fake_get,
            clock=lambda: now[0],
        )

        first = client.get_weather_report("London")
        self.assertFalse(first.from_cache)
        self.assertEqual(call_count, 2)

        now[0] += 60.0
        second = client.get_weather_report("  london ")
        self.assertTrue(second.from_cache)
        self.assertEqual(call_count, 2)

        bypassed = client.get_weather_report("London", use_cache=False)
        self.assertFalse(bypassed.from_cache)
        self.assertEqual(call_count, 4)

        now[0] += 301.0
        expired = client.get_weather_report("London")
        self.assertFalse(expired.from_cache)
        self.assertEqual(call_count, 6)

    def test_forecast_failure_preserves_current_weather_and_skips_cache(self) -> None:
        call_count = 0

        def fake_get(url: str, params: dict, timeout: int) -> FakeResponse:
            nonlocal call_count
            call_count += 1
            if url == CURRENT_WEATHER_URL:
                return FakeResponse(200, _make_current_payload("Tokyo", "JP", 20.0, 50, "clear sky", 2.0))
            raise requests.exceptions.Timeout("timed out")

        client = OpenWeatherClient(api_key="valid_test_key", http_get=fake_get)
        report = client.get_weather_report("Tokyo")
        self.assertEqual(report.current.city, "Tokyo")
        self.assertEqual(report.forecast, ())
        self.assertIsNotNone(report.forecast_warning)

        # Partial reports should not be cached.
        client.get_weather_report("Tokyo")
        self.assertEqual(call_count, 4)


class TestCLIAndGUI(unittest.TestCase):
    def test_interactive_loop_handles_cities_errors_and_blank_exit(self) -> None:
        def fake_get(url: str, params: dict, timeout: int) -> FakeResponse:
            if params["q"] == "Mumbai":
                if url == CURRENT_WEATHER_URL:
                    return FakeResponse(200, _make_current_payload("Mumbai", "IN", 29.0, 74, "humid", 3.5))
                return FakeResponse(200, _make_forecast_payload(29.0))
            return FakeResponse(404)

        client = OpenWeatherClient(api_key="valid_test_key", http_get=fake_get)
        inputs = iter(["Mumbai", "NoSuchCity", ""])
        outputs: list[str] = []

        exit_code = cli_main.run_interactive_loop(
            client,
            input_fn=lambda _prompt: next(inputs),
            output_fn=outputs.append,
        )
        self.assertEqual(exit_code, 0)
        joined = "\n".join(outputs)
        self.assertIn("Mumbai, IN", joined)
        self.assertIn("29.0 °C", joined)
        self.assertIn("Error: City 'NoSuchCity' was not found.", joined)
        self.assertIn("Goodbye!", joined)

    def test_single_city_cli_main_success_and_error(self) -> None:
        def fake_requests_get(url: str, params: dict, timeout: int) -> FakeResponse:
            if params["q"] == "Sydney":
                if url == CURRENT_WEATHER_URL:
                    return FakeResponse(200, _make_current_payload("Sydney", "AU", 24.5, 55, "sunny", 5.0))
                return FakeResponse(200, _make_forecast_payload(24.5))
            return FakeResponse(404)

        with (
            patch.dict(os.environ, {"OPENWEATHER_KEY": "valid_test_key"}, clear=True),
            patch("weather_client.load_dotenv"),
            patch("weather_client.requests.get", side_effect=fake_requests_get),
            patch("sys.stdout", new_callable=io.StringIO) as stdout,
        ):
            code = cli_main.main(["Sydney"])
            self.assertEqual(code, 0)
            self.assertIn("Sydney, AU", stdout.getvalue())

            fail_code = cli_main.main(["UnknownCity"])
            self.assertEqual(fail_code, 1)

    def test_gui_updates_widgets_cleanly(self) -> None:
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Tkinter display unavailable: {exc}")
            return

        root.withdraw()
        try:
            app = WeatherAppGUI(root)
            client = OpenWeatherClient(
                api_key="valid_test_key",
                http_get=lambda url, params, timeout: (
                    FakeResponse(200, _make_current_payload("London", "GB", 15.0, 70, "light clouds", 4.5))
                    if url == CURRENT_WEATHER_URL
                    else FakeResponse(200, _make_forecast_payload(15.0))
                ),
            )
            report = client.get_weather_report("London")
            app._active_request_id = 1
            app._handle_success(1, report)

            self.assertEqual(app.location_var.get(), "London, GB")
            self.assertEqual(app.temp_var.get(), "15.0 °C")
            self.assertEqual(app.humidity_var.get(), "Humidity: 70%")
            self.assertEqual(len(app.forecast_tree.get_children()), 5)

            app._handle_error(1, "City 'X' was not found.")
            self.assertIn("Error: City 'X' was not found.", app.status_var.get())
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()
