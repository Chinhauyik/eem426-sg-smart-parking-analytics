
from datetime import datetime
from uuid import uuid4

from common import (
    SGT,
    CARPARK_URL,
    WEATHER_URL,
    fetch_json,
    save_jsonl_gz,
    write_log,
    now_sgt,
)


def main():
    run_id = uuid4().hex

    stamp = datetime.now(SGT).strftime(
        "%Y%m%d_%H%M%S"
    )

    filename = f"{stamp}_{run_id[:8]}.jsonl.gz"

    weather_count = 0
    parking_count = 0

    # 1. Collect weather data
    try:
        weather_data = fetch_json(
            WEATHER_URL,
            params={
                "latitude": 1.3521,
                "longitude": 103.8198,
                "current": (
                    "temperature_2m,"
                    "relative_humidity_2m,"
                    "precipitation,"
                    "rain,"
                    "wind_speed_10m,"
                    "weather_code"
                ),
                "timezone": "Asia/Singapore",
            }
        )

        current = weather_data.get("current", {})

        if not current.get("time"):
            raise ValueError("Missing weather timestamp")

        weather_record = {
            "run_id": run_id,
            "collection_type": "live",
            "collected_at_sgt": now_sgt(),
            "weather_timestamp": current.get("time"),
            "weather_interval": current.get("interval"),
            "latitude": weather_data.get("latitude"),
            "longitude": weather_data.get("longitude"),
            "temp_c": current.get("temperature_2m"),
            "humidity_pct": current.get(
                "relative_humidity_2m"
            ),
            "precipitation_mm": current.get(
                "precipitation"
            ),
            "rain_mm": current.get("rain"),
            "wind_speed_kmh": current.get(
                "wind_speed_10m"
            ),
            "weather_code": current.get("weather_code"),
        }

        save_jsonl_gz(
            f"data/raw/weather/live/{filename}",
            [weather_record]
        )

        weather_count = 1

    except Exception as error:
        write_log(
            f"WEATHER FAILED | {run_id} | {error}"
        )

    # 2. Collect live carpark availability
    try:
        data = fetch_json(CARPARK_URL)
        collected_at = now_sgt()

        items = data.get("items", [])

        if not items:
            raise ValueError("No API items returned")

        item = items[0]

        api_timestamp = item.get("timestamp")
        carparks = item.get("carpark_data", [])

        if not api_timestamp or not carparks:
            raise ValueError("Invalid carpark snapshot")

        records = []

        for cp in carparks:
            records.append({
                "run_id": run_id,
                "collection_type": "live",
                "collected_at_sgt": collected_at,
                "requested_at_sgt": None,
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

        save_jsonl_gz(
            f"data/raw/carpark/live/{filename}",
            records
        )

        parking_count = len(records)

    except Exception as error:
        write_log(
            f"CARPARK FAILED | {run_id} | {error}"
        )

    # 3. Collection summary
    if parking_count > 0 and weather_count > 0:
        status = "SUCCESS"
    elif parking_count > 0 or weather_count > 0:
        status = "PARTIAL"
    else:
        status = "FAILED"

    write_log(
        f"LIVE {status} | "
        f"run_id={run_id} | "
        f"parking_rows={parking_count} | "
        f"weather_rows={weather_count}"
    )

    if status != "SUCCESS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
