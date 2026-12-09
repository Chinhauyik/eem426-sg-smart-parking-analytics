
import json
import gzip
import time
import requests

from pathlib import Path
from datetime import datetime, timezone, timedelta

SGT = timezone(timedelta(hours=8))

CARPARK_URL = (
    "https://api.data.gov.sg/v1/transport/carpark-availability"
)

INFO_API_URL = (
    "https://data.gov.sg/api/action/datastore_search"
)

INFO_DATASET_ID = "d_23f946fa557947f93a8043bbef41dd09"

WEATHER_URL = "https://api.open-meteo.com/v1/forecast"

SESSION = requests.Session()

FOLDERS = [
    "data/raw/carpark/live",
    "data/raw/carpark/historical",
    "data/raw/weather/live",
    "data/raw/weather/historical",
    "data/raw/metadata",
    "logs",
]

for folder in FOLDERS:
    Path(folder).mkdir(parents=True, exist_ok=True)


def now_sgt():
    return datetime.now(SGT).isoformat()


def fetch_json(url, params=None, retries=4):
    for attempt in range(retries):
        try:
            response = SESSION.get(
                url,
                params=params,
                timeout=30
            )

            response.raise_for_status()
            return response.json()

        except requests.RequestException as error:
            if attempt == retries - 1:
                raise

            delay = 2 ** (attempt + 1)

            if (
                error.response is not None
                and error.response.status_code == 429
            ):
                delay = max(delay, 15)

                retry_after = error.response.headers.get(
                    "Retry-After", ""
                )

                if retry_after.isdigit():
                    delay = max(delay, int(retry_after))

            print(
                f"Request failed: {type(error).__name__}. "
                f"Retrying in {delay}s",
                flush=True
            )

            time.sleep(delay)


def save_jsonl_gz(path, records):
    path = Path(path)
    temp_path = Path(str(path) + ".tmp")

    path.parent.mkdir(parents=True, exist_ok=True)

    with gzip.open(temp_path, "wt", encoding="utf-8") as file:
        for record in records:
            file.write(json.dumps(record) + "\n")

    temp_path.replace(path)


def write_log(message):
    entry = f"{now_sgt()} | {message}"

    with open(
        "logs/collection.log",
        "a",
        encoding="utf-8"
    ) as file:
        file.write(entry + "\n")

    print(entry, flush=True)
