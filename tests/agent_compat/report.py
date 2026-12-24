"""Reduce bounded receipts, never upstream console output, to agent evidence."""

import json
import os
from pathlib import Path
import sys

from watch import CHANNELS, HOSTS, OBSERVE, digest, read

OUTCOMES = (
    "pass",
    "install-failed",
    "install-timeout",
    "invalid-lock",
    "smoke-failed",
    "smoke-timeout",
    "unresolved",
)


def receipt(folder, host, lane, fingerprint):
    name = f"{host}-{lane}"
    path = folder / name / (name + ".json")
    try:
        if path.stat().st_size > 1024:
            return "invalid"
        data = read(path)
        if (
            data["host"] == host
            and data["lane"] == lane
            and data["plan"] == fingerprint
            and data["result"] in OUTCOMES
        ):
            return data["result"]
    except FileNotFoundError:
        return "missing"
    except (ValueError, KeyError, TypeError, OSError):
        pass
    return "invalid"


def classify(latest, locked):
    pair = (latest, locked)
    if any(x in ("invalid", "missing") for x in pair):
        return "incomplete"
    if "unresolved" in pair:
        return "discovery"
    if any(x.startswith("install") or x == "invalid-lock" for x in pair):
        return "installation"
    if "smoke-timeout" in pair:
        return "timeout"
    if locked != "pass":
        return "control-failed" if latest == "pass" else "both-failed"
    return "pass" if latest == "pass" else "suspected-upstream"


def report(plan, folder, contracts, previous=None):
    fingerprint = digest(plan)
    releases = plan["releases"]
    rows = []
    alerts = []
    if contracts != "success":
        alerts.append("fixture-suite")
    for host, version in sorted(plan["registry"].items()):
        row = dict(id=host, plugin=version, coverage="unprobed")
        if host in OBSERVE:
            row.update(coverage="metadata", upstream=OBSERVE[host])
        if host in HOSTS:
            results = {
                lane: receipt(folder, host, lane, fingerprint)
                for lane in ("latest", "locked")
            }
            status = classify(**results)
            row.update(coverage="host", status=status, **results)
            if status != "pass":
                alerts.append(f"{host}:{status}")
        if host in CHANNELS:
            name = CHANNELS[host]
            public = releases[name].get("version")
            row.update(channel=name, published=public)
            if public and version != public:
                alerts.append(f"{host}:release-drift")
        rows.append(row)
    for key, release in releases.items():
        if "error" in release:
            alerts.append(key + ":unavailable")
    prior = previous["plan"]["releases"] if previous else {}
    changes = [k for k in releases if k in prior and prior[k] != releases[k]]
    incidents = {}
    for alert in sorted(alerts):
        key = alert.split(":")[0]
        context = {
            k: releases[k]
            for k in (
                *HOSTS.get(key, ()),
                *([CHANNELS[key]] if key in CHANNELS else []),
            )
        }
        incidents[alert] = digest([alert, plan["registry"].get(key), context])[:16]
    old = previous["incidents"] if previous else {}
    return dict(
        schema=1,
        plan=plan,
        rows=rows,
        contracts=contracts,
        incidents=incidents,
        previous=bool(previous),
        changed=changes,
        recurring=[k for k in incidents if incidents[k] == old.get(k)],
        cleared=sorted(old.keys() - incidents.keys()),
    )


def summary(data):
    lines = [
        "## Integration watch",
        "",
        "Host | Locked | Latest | Control / candidate | Finding",
        "---|---|---|---|---",
    ]
    plan = data["plan"]
    for row in data["rows"]:
        if row["coverage"] != "host":
            continue
        host = row["id"]
        package = HOSTS[host][0]
        lines.append(
            " | ".join(
                [
                    host,
                    plan["controls"][host][package],
                    plan["releases"][package].get("version", "?"),
                    row["locked"] + " / " + row["latest"],
                    row["status"],
                ]
            )
        )
    lines += [
        "",
        f"Cross-platform fixtures: {data['contracts']}",
        "Metadata only: " + ", ".join(sorted(OBSERVE)),
        "No live probe: "
        + ", ".join(r["id"] for r in data["rows"] if r["coverage"] == "unprobed"),
        "Prior scheduled report: "
        + ("available" if data["previous"] else "unavailable"),
        "Changed sources: " + (", ".join(data["changed"]) or "none observed"),
        "Cleared: " + (", ".join(data["cleared"]) or "none observed"),
        "",
        "### Triage",
    ]
    for alert, key in data["incidents"].items():
        lines.append(
            f"- {alert} ({'recurring' if alert in data['recurring'] else 'investigate'}, {key})"
        )
    lines.append(
        "See compatibility-report.json and .agents/skills/integration-watch/SKILL.md. No automatic releases."
    )
    return "\n\n".join(
        ["\n".join(lines[: 4 + len(HOSTS)]), "\n\n".join(lines[4 + len(HOSTS) :])]
    )


if __name__ == "__main__":
    plan = read(Path("plan.json"))
    if digest(plan) != os.environ.get("PLAN_DIGEST", digest(plan)):
        sys.exit("wrong plan")
    try:
        previous = read(Path("previous/compatibility-report.json"))
        if previous["schema"] != 1:
            previous = None
    except (OSError, ValueError, KeyError):
        previous = None
    result = report(
        plan, Path("receipts"), os.environ.get("CONTRACTS", "unknown"), previous
    )
    Path("compatibility-report.json").write_text(json.dumps(result, indent=2))
    print(summary(result))
    if "GITHUB_STEP_SUMMARY" in os.environ:
        Path(os.environ["GITHUB_STEP_SUMMARY"]).write_text(summary(result))
    sys.exit(bool(result["incidents"]))
