"""Optional Tkinter desktop GUI for the OpenWeather Live Weather App."""

from __future__ import annotations

import threading
import tkinter as tk
from tkinter import ttk

from formatting import (
    format_humidity,
    format_location,
    format_temperature,
    format_wind_speed,
)
from weather_client import OpenWeatherClient, WeatherClientError, WeatherReport


class WeatherAppGUI:
    """Desktop Tkinter interface displaying live weather and a 5-day forecast."""

    def __init__(self, root: tk.Tk, units: str = "metric") -> None:
        self.root = root
        self.root.title("OpenWeather App")
        self.root.geometry("680x500")
        self.root.minsize(580, 440)

        self.units_var = tk.StringVar(value=units if units in ("metric", "imperial") else "metric")
        self.city_var = tk.StringVar()
        self.status_var = tk.StringVar(value="Enter a city name to view live weather and forecast.")

        self.location_var = tk.StringVar(value="No city loaded")
        self.temp_var = tk.StringVar(value="--")
        self.feels_like_var = tk.StringVar(value="Feels like: --")
        self.humidity_var = tk.StringVar(value="Humidity: --")
        self.wind_var = tk.StringVar(value="Wind: --")
        self.desc_var = tk.StringVar(value="Condition: --")

        self.client = OpenWeatherClient(units=self.units_var.get())
        self._active_request_id = 0

        self._build_layout()

    def _build_layout(self) -> None:
        container = ttk.Frame(self.root, padding=16)
        container.pack(fill=tk.BOTH, expand=True)

        # Search bar
        search_frame = ttk.Frame(container)
        search_frame.pack(fill=tk.X, pady=(0, 12))

        ttk.Label(search_frame, text="City:").pack(side=tk.LEFT, padx=(0, 8))
        self.city_entry = ttk.Entry(search_frame, textvariable=self.city_var, width=28)
        self.city_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))
        self.city_entry.bind("<Return>", lambda _event: self.fetch_weather())
        self.city_entry.focus_set()

        self.units_box = ttk.Combobox(
            search_frame,
            textvariable=self.units_var,
            values=("metric", "imperial"),
            state="readonly",
            width=9,
        )
        self.units_box.pack(side=tk.LEFT, padx=(0, 8))
        self.units_box.bind("<<ComboboxSelected>>", self._on_units_changed)

        self.search_button = ttk.Button(search_frame, text="Get Weather", command=self.fetch_weather)
        self.search_button.pack(side=tk.LEFT, padx=(0, 6))

        self.refresh_button = ttk.Button(
            search_frame,
            text="Refresh",
            command=lambda: self.fetch_weather(use_cache=False),
        )
        self.refresh_button.pack(side=tk.LEFT)

        # Current weather summary card
        current_card = ttk.LabelFrame(container, text="Current Weather", padding=14)
        current_card.pack(fill=tk.X, pady=(0, 12))

        header_row = ttk.Frame(current_card)
        header_row.pack(fill=tk.X)
        ttk.Label(
            header_row,
            textvariable=self.location_var,
            font=("Segoe UI", 14, "bold"),
        ).pack(side=tk.LEFT)
        ttk.Label(
            header_row,
            textvariable=self.temp_var,
            font=("Segoe UI", 18, "bold"),
        ).pack(side=tk.RIGHT)

        details_row = ttk.Frame(current_card)
        details_row.pack(fill=tk.X, pady=(8, 0))
        ttk.Label(details_row, textvariable=self.desc_var).grid(row=0, column=0, sticky=tk.W, padx=(0, 20))
        ttk.Label(details_row, textvariable=self.feels_like_var).grid(row=0, column=1, sticky=tk.W, padx=(0, 20))
        ttk.Label(details_row, textvariable=self.humidity_var).grid(row=1, column=0, sticky=tk.W, padx=(0, 20), pady=(4, 0))
        ttk.Label(details_row, textvariable=self.wind_var).grid(row=1, column=1, sticky=tk.W, padx=(0, 20), pady=(4, 0))

        # 5-Day Forecast Table
        forecast_frame = ttk.LabelFrame(container, text="5-Day Forecast", padding=10)
        forecast_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 10))

        columns = ("date", "temp", "humidity", "wind", "description")
        self.forecast_tree = ttk.Treeview(forecast_frame, columns=columns, show="headings", height=6)
        self.forecast_tree.heading("date", text="Date")
        self.forecast_tree.heading("temp", text="Temp")
        self.forecast_tree.heading("humidity", text="Humidity")
        self.forecast_tree.heading("wind", text="Wind")
        self.forecast_tree.heading("description", text="Description")

        self.forecast_tree.column("date", width=110, anchor=tk.W)
        self.forecast_tree.column("temp", width=90, anchor=tk.E)
        self.forecast_tree.column("humidity", width=85, anchor=tk.E)
        self.forecast_tree.column("wind", width=95, anchor=tk.E)
        self.forecast_tree.column("description", width=210, anchor=tk.W)

        self.forecast_tree.pack(fill=tk.BOTH, expand=True)

        # Status bar
        status_label = ttk.Label(container, textvariable=self.status_var, relief=tk.SUNKEN, anchor=tk.W, padding=(8, 4))
        status_label.pack(fill=tk.X)

    def _on_units_changed(self, _event: tk.Event[tk.Misc]) -> None:
        self.client.units = self.units_var.get()
        if self.city_var.get().strip():
            self.fetch_weather()

    def _set_loading(self, loading: bool) -> None:
        state = tk.DISABLED if loading else tk.NORMAL
        self.search_button.config(state=state)
        self.refresh_button.config(state=state)

    def fetch_weather(self, use_cache: bool = True) -> None:
        """Start a non-blocking lookup for the entered city."""
        city = self.city_var.get().strip()
        if not city:
            self.status_var.set("Please enter a city name.")
            return

        self.client.units = self.units_var.get()
        self._active_request_id += 1
        request_id = self._active_request_id
        self._set_loading(True)
        self.status_var.set(f"Fetching weather for '{city}'...")

        def worker() -> None:
            try:
                report = self.client.get_weather_report(city, use_cache=use_cache)
                self.root.after(0, lambda: self._handle_success(request_id, report))
            except WeatherClientError as exc:
                self.root.after(0, lambda err=str(exc): self._handle_error(request_id, err))
            except Exception:
                self.root.after(
                    0,
                    lambda: self._handle_error(request_id, "Unexpected error while retrieving weather data."),
                )

        threading.Thread(target=worker, daemon=True).start()

    def _handle_success(self, request_id: int, report: WeatherReport) -> None:
        if request_id != self._active_request_id:
            return

        self._set_loading(False)
        current = report.current
        self.location_var.set(format_location(current.city, current.country))
        self.temp_var.set(format_temperature(current.temperature, report.units))
        self.feels_like_var.set(f"Feels like: {format_temperature(current.feels_like, report.units)}")
        self.humidity_var.set(f"Humidity: {format_humidity(current.humidity)}")
        self.wind_var.set(f"Wind: {format_wind_speed(current.wind_speed, report.units)}")
        self.desc_var.set(f"Condition: {current.description}")

        for row_id in self.forecast_tree.get_children():
            self.forecast_tree.delete(row_id)
        for day in report.forecast:
            self.forecast_tree.insert(
                "",
                tk.END,
                values=(
                    day.date,
                    format_temperature(day.temperature, report.units),
                    format_humidity(day.humidity),
                    format_wind_speed(day.wind_speed, report.units),
                    day.description,
                ),
            )

        if report.forecast_warning:
            self.status_var.set(f"Loaded current weather, but forecast failed: {report.forecast_warning}")
        elif report.from_cache:
            self.status_var.set("Loaded from 5-minute cache. Click Refresh for a live update.")
        else:
            self.status_var.set("Weather updated successfully.")

    def _handle_error(self, request_id: int, message: str) -> None:
        if request_id != self._active_request_id:
            return
        self._set_loading(False)
        self.status_var.set(f"Error: {message}")


def launch_gui(units: str = "metric") -> None:
    """Create and run the Tkinter weather application window."""
    root = tk.Tk()
    WeatherAppGUI(root, units=units)
    root.mainloop()


if __name__ == "__main__":
    launch_gui()
