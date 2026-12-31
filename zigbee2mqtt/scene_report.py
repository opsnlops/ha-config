"""Produce a standalone report without credentials, external resources or live controls."""
import json
from pathlib import Path


def render(snapshot):
    endpoints = []
    for bridge, data in snapshot["bridges"].items():
        for row in data["rows"]:
            endpoints.append(dict(bridge=bridge, name=row["name"], endpoint=row["endpoint"],
                                  groups=row.get("groups", []), tables=[
                                      {k: table.get(k) for k in ("groupid", "capacity", "scenecount")}
                                      for table in row["tables"]]))
    report = {k: snapshot[k] for k in ("captured", "scope", "comparison")}
    report["endpoints"] = endpoints
    # Treat device names and Zigbee responses as untrusted text.
    payload = json.dumps(report, ensure_ascii=True).replace("<", r"\u003c")
    return Path(__file__).with_name("scene_report.html").read_text().replace("__SNAPSHOT__", payload)
