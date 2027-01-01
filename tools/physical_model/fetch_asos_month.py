"""Download one public nationwide ASOS calendar month, without route inputs."""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.physical_model.grade_cohorts import _outside_repo, _sha256


URL = "https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py"
STATES = (
    "AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO "
    "MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY"
).split()


def daily_query(day: pd.Timestamp) -> dict[str, str]:
    return {
        "network": ",".join(f"{state}_ASOS" for state in STATES),
        "sts": day.strftime("%Y-%m-%dT00:00:00Z"),
        "ets": (day + pd.Timedelta(days=1)).strftime("%Y-%m-%dT00:00:00Z"),
        "data": "tmpf,dwpf,relh,drct,sknt,p01i,mslp,gust",
        "report_type": "3", "tz": "Etc/UTC", "latlon": "yes", "elev": "yes",
        "format": "onlycomma",
    }


def fetch_month(month: str, output: Path) -> None:
    """Fetch complete public daily US batches; resume only verified completed days."""
    try:
        start = pd.Timestamp(f"{month}-01", tz="UTC")
    except ValueError as exc:
        raise ValueError("Month must be YYYY-MM") from exc
    if start.strftime("%Y-%m") != month:
        raise ValueError("Month must be YYYY-MM")
    output = _outside_repo(output)
    output.mkdir(parents=True, exist_ok=True)
    stop = start + pd.DateOffset(months=1)
    for day in pd.date_range(start, stop, freq="D", inclusive="left"):
        key = day.strftime("%Y-%m-%d")
        target = output / key
        query = daily_query(day)
        if target.exists():
            metadata = json.loads((target / "receipt.json").read_text())
            if metadata["query"] != query or _sha256(target / "response.csv") != metadata["sha256"]:
                raise ValueError(f"Existing public ASOS cache is corrupt or mismatched: {key}")
            continue
        # No retry on 429/503: stop and let the operator resume later.
        time.sleep(2)
        with urlopen(f"{URL}?{urlencode(query)}", timeout=180) as response:
            data = response.read()
        lines = csv.reader(io.StringIO(data.decode("utf-8")))
        header = next(lines, [])
        if not {"station", "valid", "lat", "lon", "tmpf", "drct", "sknt"}.issubset(header) or not next(lines, None):
            raise ValueError(f"ASOS response is empty or not the expected CSV: {key}")
        with tempfile.TemporaryDirectory(prefix=".download-", dir=output) as temporary:
            staging = Path(temporary)
            (staging / "response.csv").write_bytes(data)
            receipt = {
                "provider": "Iowa Environmental Mesonet", "url": URL, "query": query,
                "retrieved_at": datetime.now(timezone.utc).isoformat(),
                "sha256": _sha256(staging / "response.csv"),
            }
            (staging / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
            os.rename(staging, target)
        print(f"Downloaded public ASOS day {key}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--month", required=True, help="Public UTC calendar month, YYYY-MM")
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    fetch_month(args.month, args.output_dir)


if __name__ == "__main__":
    main()
