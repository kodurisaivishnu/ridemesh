"""Verify the provisioned dashboard and its queries against a running local broker."""

import json
import urllib.request
from urllib.error import URLError

from otel_smoke import GRAFANA, query, wait_for


def dashboard_ready() -> bool:
    url = f"{GRAFANA}/api/dashboards/uid/ridemesh-redpanda"
    try:
        with urllib.request.urlopen(url, timeout=5) as response:  # noqa: S310
            panels = json.load(response)["dashboard"]["panels"]
    except URLError:
        return False

    results = {}
    for panel in panels:
        expr = panel["targets"][0]["expr"]
        reply = query("prometheus/api/v1/query", {"query": expr})
        if not reply or not reply["data"]["result"]:
            return False
        results[panel["title"]] = float(reply["data"]["result"][0]["value"][1])
    if results.get("Scrape success (1 = up)") != 1 or results.get("Brokers", 0) < 1:
        return False
    for name, value in results.items():
        print(f"{name}: {value:g}")
    return len(results) == 6 and results.get("Unavailable partitions") == 0


if __name__ == "__main__":
    raise SystemExit(0 if wait_for("Redpanda", dashboard_ready) else 1)
