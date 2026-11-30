"""CLI entry point for the OpenWeather Live Weather App."""

from __future__ import annotations

import argparse
from typing import Callable, Sequence

from formatting import format_weather_report
from weather_client import OpenWeatherClient, WeatherClientError


def build_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser."""
    parser = argparse.ArgumentParser(
        description="Fetch live weather and a 5-day forecast from OpenWeather."
    )
    parser.add_argument(
        "city",
        nargs="?",
        help="Optional city name for a single lookup (omit to start interactive loop).",
    )
    parser.add_argument(
        "--gui",
        action="store_true",
        help="Launch the Tkinter desktop interface instead of the CLI.",
    )
    parser.add_argument(
        "--units",
        choices=("metric", "imperial"),
        default="metric",
        help="Temperature and wind speed units (default: metric).",
    )
    parser.add_argument(
        "--no-cache",
        action="store_true",
        help="Bypass the in-memory response cache.",
    )
    return parser


def lookup_and_display(
    client: OpenWeatherClient,
    city: str,
    *,
    use_cache: bool = True,
    output_fn: Callable[[str], None] = print,
) -> bool:
    """Fetch a weather report for a city and print either the report or error."""
    try:
        report = client.get_weather_report(city, use_cache=use_cache)
    except WeatherClientError as exc:
        output_fn(f"Error: {exc}")
        return False

    output_fn(format_weather_report(report))
    return True


def run_interactive_loop(
    client: OpenWeatherClient,
    *,
    use_cache: bool = True,
    input_fn: Callable[[str], str] = input,
    output_fn: Callable[[str], None] = print,
) -> int:
    """Run the interactive prompt loop until the user submits a blank line or EOF."""
    output_fn("OpenWeather CLI — enter a city name, or press Enter on a blank line to quit.")
    while True:
        try:
            city = input_fn("\nCity (blank to quit): ").strip()
        except (EOFError, KeyboardInterrupt):
            output_fn("\nGoodbye!")
            return 0

        if not city:
            output_fn("Goodbye!")
            return 0

        lookup_and_display(client, city, use_cache=use_cache, output_fn=output_fn)


def main(argv: Sequence[str] | None = None) -> int:
    """Parse CLI arguments and run the requested interface."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.gui:
        from gui import launch_gui

        launch_gui(units=args.units)
        return 0

    client = OpenWeatherClient(units=args.units)
    use_cache = not args.no_cache

    if args.city:
        ok = lookup_and_display(client, args.city, use_cache=use_cache)
        return 0 if ok else 1

    return run_interactive_loop(client, use_cache=use_cache)


if __name__ == "__main__":
    raise SystemExit(main())
