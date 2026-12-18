"""Generate this teaching fixture. It is not a real courier dataset."""
import argparse
import csv
from datetime import date, timedelta
import math
from pathlib import Path
import random

FIELDS = ["order_id", "order_date", "distance_km", "weight_kg", "booked_hour", "carrier_backlog", "promised_days", "service_level", "region", "actual_transit_days", "delayed", "label_available_at"]


def generate(path):
    rng = random.Random(615)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        for i in range(900):
            distance = round(rng.uniform(5, 900), 1)
            weight = round(rng.uniform(.1, 25), 2)
            hour, backlog = rng.randrange(6, 23), rng.randrange(0, 65)
            service = rng.choice(["standard", "standard", "express"])
            region = rng.choice(["Auckland", "Wellington", "Canterbury", "Otago"])
            promise = 1 if service == "express" else rng.choice([2, 3, 4])
            logit = -4.4 + .002 * distance + .06 * backlog + .9 * (hour >= 16) + .015 * weight
            logit += .3 * (service == "express") + .5 * (region in ["Canterbury", "Otago"]) - .15 * promise
            logit += .4 * (i >= 720)  # Explicit synthetic drift; no claim of real-world rates.
            delayed = int(rng.random() < 1 / (1 + math.exp(-logit)))
            actual = promise + rng.randrange(1, 5) if delayed else max(0, promise - rng.randrange(0, 3))
            writer.writerow({"order_id": f"SYN-{i+1:04}", "order_date": (date(2024, 1, 1) + timedelta(days=i)).isoformat(),
                "distance_km": distance, "weight_kg": "" if i % 19 == 0 else weight, "booked_hour": hour,
                "carrier_backlog": backlog, "promised_days": promise, "service_level": service,
                "region": region, "actual_transit_days": actual, "delayed": delayed,
                "label_available_at": (date(2024, 1, 1) + timedelta(days=i+actual+(i%3))).isoformat()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True)
    generate(parser.parse_args().out)
