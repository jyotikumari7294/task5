"""Shared value and report formatting helpers for CLI and GUI displays."""

from __future__ import annotations

from weather_client import WeatherReport


def unit_symbols(units: str) -> tuple[str, str]:
    """Return (temperature_unit, wind_speed_unit) for the selected OpenWeather units."""
    if units == "imperial":
        return "°F", "mph"
    if units == "standard":
        return "K", "m/s"
    return "°C", "m/s"


def format_temperature(value: float | int | None, units: str = "metric") -> str:
    """Format a temperature value with its unit symbol."""
    if value is None:
        return "N/A"
    temp_unit, _ = unit_symbols(units)
    return f"{value:.1f} {temp_unit}"


def format_humidity(value: int | float | None) -> str:
    """Format a humidity percentage safely."""
    if value is None:
        return "N/A"
    return f"{int(round(value))}%"


def format_wind_speed(value: float | int | None, units: str = "metric") -> str:
    """Format a wind speed value with its unit."""
    if value is None:
        return "N/A"
    _, speed_unit = unit_symbols(units)
    return f"{value:.1f} {speed_unit}"


def format_location(city: str, country: str) -> str:
    """Format city and optional country code cleanly."""
    return f"{city}, {country}" if country else city


def format_weather_report(report: WeatherReport) -> str:
    """Render a full current-weather summary and 5-day forecast table for the terminal."""
    current = report.current
    location = format_location(current.city, current.country)
    cache_tag = " [cached]" if report.from_cache else ""

    lines = [
        f"\n=== Weather for {location}{cache_tag} ===",
        f"Temperature : {format_temperature(current.temperature, report.units)}",
    ]
    if current.feels_like is not None:
        lines.append(f"Feels like  : {format_temperature(current.feels_like, report.units)}")
    lines.extend(
        [
            f"Humidity    : {format_humidity(current.humidity)}",
            f"Condition   : {current.description}",
            f"Wind speed  : {format_wind_speed(current.wind_speed, report.units)}",
        ]
    )

    if report.forecast:
        lines.append("\n5-Day Forecast:")
        date_w = max(10, max(len(day.date) for day in report.forecast))
        temp_strs = [format_temperature(day.temperature, report.units) for day in report.forecast]
        temp_w = max(8, max(len(t) for t in temp_strs))
        hum_strs = [format_humidity(day.humidity) for day in report.forecast]
        hum_w = max(8, max(len(h) for h in hum_strs))
        desc_w = max(11, max(len(day.description) for day in report.forecast))

        header = (
            f"  {'Date':<{date_w}} | {'Temp':>{temp_w}} | "
            f"{'Humidity':>{hum_w}} | {'Description':<{desc_w}}"
        )
        divider = f"  {'-' * date_w}-+-{'-' * temp_w}-+-{'-' * hum_w}-+-{'-' * desc_w}"
        lines.append(header)
        lines.append(divider)
        for day, temp_str, hum_str in zip(report.forecast, temp_strs, hum_strs):
            lines.append(
                f"  {day.date:<{date_w}} | {temp_str:>{temp_w}} | "
                f"{hum_str:>{hum_w}} | {day.description:<{desc_w}}"
            )
    elif report.forecast_warning:
        lines.append(f"\nForecast unavailable: {report.forecast_warning}")

    return "\n".join(lines)
