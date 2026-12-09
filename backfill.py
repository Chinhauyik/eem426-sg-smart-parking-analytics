
import os
import csv
import gzip
import json
import time

from pathlib import Path
from datetime import datetime, timedelta

from common import (
    SGT,
    CARPARK_URL,
    INFO_API_URL,
    INFO_DATASET_ID,
    WEATHER_URL,
    fetch_json,
    save_jsonl_gz,
    write_log,
    now_sgt,
)


# ==========================================
# CONFIGURATION
# ==========================================

DAYS_TO_FETCH = int(
    os.environ.get("DAYS_TO_FETCH", "14")
)

STEP_MINUTES = 30
REQUEST_DELAY = 2.0
EXPECTED_SNAPS = 1440 // STEP_MINUTES
MIN_COMPLETION_RATE = 0.95

if not 1 <= DAYS_TO_FETCH <= 30:
    raise ValueError("Days must be between 1 and 30")


# ==========================================
# 1. HDB CARPARK METADATA
# ==========================================

def collect_metadata():

    output = Path(
        "data/raw/metadata/hdb_carpark_info.csv"
    )

    output.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    if output.exists():
        print("Metadata already exists", flush=True)
        return

    all_records = []
    offset = 0

    while True:

        data = fetch_json(
            INFO_API_URL,
            params={
                "resource_id": INFO_DATASET_ID,
                "limit": 1000,
                "offset": offset,
            }
        )

        records = data.get(
            "result", {}
        ).get("records", [])

        if not records:
            break

        all_records.extend(records)

        if len(records) < 1000:
            break

        offset += len(records)
        time.sleep(1)

    if not all_records:
        raise ValueError("No metadata records returned")

    fieldnames = sorted({
        key
        for record in all_records
        for key in record
        if key != "_id"
    })

    temp_file = Path(str(output) + ".tmp")

    with open(
        temp_file,
        "w",
        newline="",
        encoding="utf-8"
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=fieldnames,
            extrasaction="ignore"
        )

        writer.writeheader()
        writer.writerows(all_records)

    temp_file.replace(output)

    write_log(
        f"METADATA SUCCESS | "
        f"rows={len(all_records)} | "
        f"file={output}"
    )


# ==========================================
# 2. HISTORICAL WEATHER
# ==========================================

def collect_weather(start_date, end_date):

    data = fetch_json(
        WEATHER_URL,
        params={
            "latitude": 1.3521,
            "longitude": 103.8198,
            "hourly": (
                "temperature_2m,"
                "relative_humidity_2m,"
                "precipitation,"
                "rain,"
                "wind_speed_10m,"
                "weather_code"
            ),
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "timezone": "Asia/Singapore",
        }
    )

    retrieved_at = now_sgt()

    hourly = data.get("hourly", {})
    timestamps = hourly.get("time", [])

    if not timestamps:
        raise ValueError("No historical weather returned")

    def value(key, index):

        values = hourly.get(key, [])

        if index < len(values):
            return values[index]

        return None

    records_by_day = {}

    for i, timestamp in enumerate(timestamps):

        day = timestamp[:10].replace("-", "")

        record = {
            "collection_type": "backfill",
            "collected_at_sgt": retrieved_at,
            "weather_timestamp": timestamp,
            "weather_source": "open_meteo_forecast_api",
            "latitude": data.get("latitude"),
            "longitude": data.get("longitude"),
            "temp_c": value("temperature_2m", i),
            "humidity_pct": value(
                "relative_humidity_2m", i
            ),
            "precipitation_mm": value(
                "precipitation", i
            ),
            "rain_mm": value("rain", i),
            "wind_speed_kmh": value(
                "wind_speed_10m", i
            ),
            "weather_code": value("weather_code", i),
        }

        records_by_day.setdefault(day, []).append(record)

    complete = True
    current_date = start_date

    while current_date <= end_date:

        day = current_date.strftime("%Y%m%d")
        records = records_by_day.get(day, [])

        output = (
            "data/raw/weather/historical/"
            f"weather_{day}.jsonl.gz"
        )

        unique_hours = {
            record["weather_timestamp"]
            for record in records
        }

        if len(unique_hours) == 24 and len(records) == 24:
            status = "SUCCESS"

        elif records:
            status = "PARTIAL"
            complete = False

        else:
            status = "FAILED"
            complete = False

        if records:
            save_jsonl_gz(output, records)

        write_log(
            f"WEATHER BACKFILL {status} | "
            f"date={day} | "
            f"rows={len(records)} | "
            f"unique_hours={len(unique_hours)}"
        )

        current_date += timedelta(days=1)

    return complete


# ==========================================
# 3. HISTORICAL CARPARK DATA
# ==========================================

def collect_carpark_day(day_start):

    day = day_start.strftime("%Y%m%d")

    output = Path(
        "data/raw/carpark/historical/"
        f"carpark_{day}.jsonl.gz"
    )

    records = []
    completed = set()

    # Load existing historical records.
    # Only missing snapshots will be requested again.

    if output.exists():

        with gzip.open(
            output, "rt", encoding="utf-8"
        ) as file:

            for line in file:

                record = json.loads(line)
                records.append(record)

                completed.add(
                    record["requested_at_sgt"]
                )

    failed_snapshots = []

    # Request one snapshot every 30 minutes.

    for minute in range(
        0, 1440, STEP_MINUTES
    ):

        snap_dt = day_start + timedelta(
            minutes=minute
        )

        requested_at = snap_dt.isoformat()

        # Skip previously collected snapshots.

        if requested_at in completed:
            continue

        dt_param = snap_dt.strftime(
            "%Y-%m-%dT%H:%M:%S"
        )

        try:

            data = fetch_json(
                CARPARK_URL,
                params={"date_time": dt_param}
            )

            retrieved_at = now_sgt()

            items = data.get("items", [])

            if not items:
                raise ValueError("No API items returned")

            item = items[0]

            api_timestamp = item.get("timestamp")
            carparks = item.get("carpark_data", [])

            if not api_timestamp or not carparks:
                raise ValueError("Invalid snapshot")

            snapshot_records = []

            for cp in carparks:

                snapshot_records.append({
                    "collection_type": "backfill",
                    "requested_at_sgt": requested_at,
                    "collected_at_sgt": retrieved_at,
                    "api_timestamp": api_timestamp,
                    "carpark_number": cp.get(
                        "carpark_number"
                    ),
                    "update_datetime": cp.get(
                        "update_datetime"
                    ),
                    "carpark_info": cp.get(
                        "carpark_info", []
                    ),
                })

            records.extend(snapshot_records)
            completed.add(requested_at)

            print(
                f"{dt_param} | "
                f"{len(snapshot_records)} rows",
                flush=True
            )

        except Exception as error:

            failed_snapshots.append(requested_at)

            write_log(
                f"SNAPSHOT FAILED | "
                f"requested_at={requested_at} | "
                f"error={error}"
            )

        time.sleep(REQUEST_DELAY)

    # Save historical records.

    if records:
        save_jsonl_gz(output, records)

    # Calculate snapshot completeness.

    ok_snaps = len(completed)
    completion_rate = ok_snaps / EXPECTED_SNAPS

    if ok_snaps == EXPECTED_SNAPS:
        status = "SUCCESS"

    elif completion_rate >= MIN_COMPLETION_RATE:
        status = "ACCEPTABLE"

    elif ok_snaps > 0:
        status = "PARTIAL"

    else:
        status = "FAILED"

    # Record collection results.

    write_log(
        f"CARPARK BACKFILL {status} | "
        f"date={day} | "
        f"snapshots={ok_snaps}/{EXPECTED_SNAPS} | "
        f"completion_rate={completion_rate:.2%} | "
        f"parking_rows={len(records)} | "
        f"missing_snapshots={EXPECTED_SNAPS - ok_snaps}"
    )

    return len(records), status


# ==========================================
# 4. MAIN PROGRAM
# ==========================================

def main():

    today = datetime.now(SGT).replace(
        hour=0,
        minute=0,
        second=0,
        microsecond=0
    )

    start_day = today - timedelta(
        days=DAYS_TO_FETCH
    )

    end_day = today - timedelta(days=1)

    write_log(
        f"BACKFILL START | "
        f"days={DAYS_TO_FETCH} | "
        f"start={start_day.date()} | "
        f"end={end_day.date()}"
    )

    all_success = True

    # --------------------------------------
    # Collect metadata
    # --------------------------------------

    try:

        collect_metadata()

    except Exception as error:

        all_success = False

        write_log(
            f"METADATA FAILED | error={error}"
        )

    # --------------------------------------
    # Collect historical weather
    # --------------------------------------

    try:

        weather_success = collect_weather(
            start_day.date(),
            end_day.date()
        )

        if not weather_success:
            all_success = False

    except Exception as error:

        all_success = False

        write_log(
            f"WEATHER BACKFILL FAILED | error={error}"
        )

    # --------------------------------------
    # Collect historical carpark availability
    # --------------------------------------

    total_rows = 0
    has_acceptable_gaps = False

    for d in range(DAYS_TO_FETCH):

        day_start = start_day + timedelta(days=d)

        rows, status = collect_carpark_day(day_start)

        total_rows += rows

        if status == "ACCEPTABLE":
            has_acceptable_gaps = True

        elif status != "SUCCESS":
            all_success = False

    # --------------------------------------
    # Determine final collection status
    # --------------------------------------

    if not all_success:
        final_status = "INCOMPLETE"

    elif has_acceptable_gaps:
        final_status = "SUCCESS_WITH_GAPS"

    else:
        final_status = "SUCCESS"

    write_log(
        f"BACKFILL {final_status} | "
        f"days={DAYS_TO_FETCH} | "
        f"total_parking_rows={total_rows}"
    )

    # Fail workflow only when collection
    # does not meet the required threshold.

    if not all_success:
        raise SystemExit(1)


# ==========================================
# START PROGRAM
# ==========================================

if __name__ == "__main__":
    main()

