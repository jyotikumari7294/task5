# Weather App with Live OpenWeather API

A Python weather application that fetches real-time current weather conditions and a 5-day forecast from the [OpenWeather API](https://openweathermap.org/api). Includes both an interactive CLI and an optional Tkinter desktop GUI.

## Features

- **Live Current Weather:** Displays city, country, temperature, feels-like temperature, humidity, weather condition description, and wind speed (`units=metric` by default for Celsius and `m/s`, with optional `imperial` mode).
- **5-Day Forecast Table:** Fetches the OpenWeather 5-day / 3-hour forecast endpoint and selects one representative entry per day (closest to 12:00) in a clean table.
- **Safe JSON Parsing & Error Handling:** Safely reads nested fields with `.get()` and clearly reports `404` (city not found), `401` (invalid or newly created unactivated API key), `429` (rate limit), unexpected status codes, missing/placeholder keys, and `requests.exceptions.RequestException` network errors.
- **Brief Response Caching:** Uses a 5-minute in-memory TTL cache per `(city, units)` to avoid redundant calls against OpenWeather's free-tier limits.
- **CLI & Tkinter GUI:** Interactive terminal prompt (`City (blank to quit):`), one-shot CLI lookup, and a non-blocking Tkinter desktop window (`--gui`).

## Project Structure

```text
.
├── weather_client.py   # OpenWeather API requests, JSON parsing, error handling, and TTL cache
├── formatting.py       # Shared formatting helpers and CLI forecast table renderer
├── main.py             # Interactive CLI loop, single-city mode, and --gui launcher
├── gui.py              # Optional Tkinter desktop GUI
├── tests/              # Automated unit tests (mocked HTTP responses)
├── requirements.txt    # Python dependencies
├── .env.example        # Template for environment variables (safe to commit)
├── .env                # Local secret file (ignored by Git — add your key here)
└── .gitignore          # Ensures .env and build caches are never committed
```

## Setup Instructions

### 1. Get an OpenWeather API Key

1. Create a free account at [https://openweathermap.org/](https://openweathermap.org/).
2. Sign in and open the **API keys** tab in your account dashboard.
3. Copy your default API key (or generate a new one).
   > **Note:** Newly generated OpenWeather API keys can take up to a couple of hours to activate. If you receive an `HTTP 401` error with a brand-new key, wait and try again later.

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure `.env`

Copy `.env.example` to `.env` (or edit the existing local `.env` file) and set your real API key:

```env
OPENWEATHER_KEY=your_actual_openweather_api_key
```

Verify that `.env` is not tracked by Git:

```bash
git status
```

## Usage

### Interactive CLI Mode

```bash
python main.py
```

Enter any city name when prompted (`London`, `Tokyo`, `New York`, `Mumbai`, `Sydney`, etc.), and press `Enter` on a blank line to quit.

### Single-City CLI Lookup

```bash
python main.py "London"
python main.py "New York" --units imperial
python main.py Tokyo --no-cache
```

### Tkinter Desktop GUI

```bash
python gui.py
```

Or launch via `main.py`:

```bash
python main.py --gui
```

## Testing

### Automated Unit Tests

Run the unit test suite (uses mocked HTTP responses so no live key or internet access is required):

```bash
python -m unittest discover -s tests -v
```

### Manual Live Verification (5+ Cities)

Once your `OPENWEATHER_KEY` is active in `.env`, run `python main.py` and test at least five cities plus an unknown city to verify live responses:

1. `London`
2. `Tokyo`
3. `New York`
4. `Mumbai`
5. `Sydney`
6. `NotARealCity123` (verifies `404` handling)

## How the API Key Is Protected

- **Stored outside source code:** The OpenWeather API key is never hardcoded in Python files; it is read at runtime via `python-dotenv` (`load_dotenv()`) and `os.getenv("OPENWEATHER_KEY")`.
- **Excluded from version control:** `.env` (and `.env.*` variants) are listed in `.gitignore`, while `.env.example` stores only a safe placeholder (`OPENWEATHER_KEY=your_key_here`). Running `git status` confirms `.env` is ignored and never staged or committed.
- **Placeholder detection:** `weather_client.py` explicitly rejects missing or placeholder keys before issuing requests.
- **No secret leakage in error messages:** When `requests` raises `RequestException`, the client catches it and returns a sanitized message rather than printing raw exception strings or request URLs that contain the `appid` query parameter.
- **Key rotation plan:** If a key is ever accidentally exposed, revoke/delete it immediately in the OpenWeather dashboard and generate a new one.
# task5
