"""Freeze public releases once. Never evaluate install commands from the registry."""

import concurrent.futures
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import time
import urllib.error
import urllib.request

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
HOSTS = {
    "claude-code": ("@anthropic-ai/claude-code",),
    "codex-cli": ("@openai/codex",),
    "opencode": ("@opencode/cli", "@opencode/plugin"),
    "deepseek-harness": ("@deepseek-ai/dsh", "@deepseek-ai/dsh-llm-mock-server"),
    "openhands": ("pypi:openhands-sdk",),
    "pi": ("@earendil-works/pi-coding-agent",),
}
OBSERVE = {
    "openclaw": "openclaw",
    "omp": "@oh-my-pi/pi-coding-agent",
    "gemini-cli": "@google/gemini-cli",
    "copilot-cli": "@github/copilot",
    "kimi-code": "@moonshot-ai/kimi-code",
    "grok": "@xai-official/grok",
    "droid": "droid",
    "codebuddy": "@tencent-ai/codebuddy-code",
    "google-antigravity": "agy:linux_amd64",
    "proma": "github:proma-ai/Proma",
    "icode": "github:openJiuwen-ai/iCode",
    "craft-agent": "github:craft-ai-agents/craft-agents-oss",
    "langgraph": "pypi:langgraph",
    "bub": "pypi:bub",
    "hermes": "github:NousResearch/hermes-agent",
    "cherry-studio": "github:CherryHQ/cherry-studio",
    "amp": "@sourcegraph/amp",
}
CHANNELS = {
    "opencode": "opencode-nowledge-mem",
    "openclaw": "@nowledge/openclaw-nowledge-mem",
    "pi": "nowledge-mem-pi",
    "omp": "nowledge-mem-omp",
    "step-code": "nowledge-mem-step-code",
    "bub": "pypi:nowledge-mem-bub",
    "langgraph": "pypi:nowledge-mem-langgraph",
}
DIRS = {"pi": "pi", "deepseek-harness": "dsh"}


def read(path):
    return json.loads(path.read_text())


def checked(value, pattern=r"[0-9][0-9a-zA-Z.+_-]{0,79}"):
    if not isinstance(value, str) or not re.fullmatch(pattern, value):
        raise ValueError("invalid metadata")
    return value


def resolve(key, target="latest"):
    if key.startswith("agy:"):
        url = f"https://antigravity-cli-auto-updater-974169037036.us-central1.run.app/manifests/{key[4:]}.json"
    elif key.startswith("pypi:"):
        url = f"https://pypi.org/pypi/{key[5:]}/json"
    elif key.startswith("github:"):
        url = f"https://api.github.com/repos/{key[7:]}/releases/latest"
    else:
        url = f"https://registry.npmjs.org/{key}/{target}"
    request = urllib.request.Request(url)
    # Shared runners can exhaust GitHub's anonymous IP quota. Do not forward
    # the job token to registry endpoints or redirected requests.
    if key.startswith("github:") and os.getenv("GH_TOKEN"):
        request.add_unredirected_header(
            "Authorization", "Bearer " + os.environ["GH_TOKEN"]
        )
    with urllib.request.urlopen(request, timeout=12) as response:
        data = json.loads(response.read(12_000_000))
    if key.startswith("agy:"):
        return dict(
            url=url,
            version=checked(data["version"]),
            sha512=checked(data["sha512"], "[a-f0-9]{128}"),
        )
    if key.startswith("github:"):
        return dict(
            url=url,
            version=checked(data["tag_name"].lstrip("v")),
            release_id=int(data["id"]),
        )
    if key.startswith("pypi:"):
        version = checked(data["info"]["version"])
        hashes = sorted(
            checked(f["digests"]["sha256"], "[a-f0-9]{64}")
            for f in data["urls"]
            if not f["yanked"] and f["packagetype"] == "bdist_wheel"
        )
        if not hashes:
            raise ValueError("no wheels")
        return dict(url=url, version=version, hashes=hashes)
    if data["name"] != key or (target != "latest" and data["version"] != target):
        raise ValueError("package mismatch")
    return dict(
        url=url,
        version=checked(data["version"]),
        integrity=checked(data["dist"]["integrity"], r"sha512-[A-Za-z0-9+/]{86}=="),
    )


def lookup(key, target="latest"):
    for attempt in range(2):
        try:
            return resolve(key, target)
        except (OSError, KeyError, TypeError, ValueError, AttributeError) as error:
            if attempt:
                if isinstance(error, urllib.error.HTTPError):
                    return {"error": f"HTTP-{error.code}"}
                return {"error": type(error).__name__}
            time.sleep(1)


def baseline(host):
    if host == "openhands":
        return {
            "pypi:openhands-sdk": checked(
                (HERE / "requirements.txt").read_text().strip().split("==")[1]
            )
        }
    manifest = read(HERE / DIRS.get(host, "") / "package.json")
    return {p: checked(manifest["dependencies"][p]) for p in HOSTS[host]}


def freeze():
    registry = read(ROOT / "integrations.json")["integrations"]
    versions = {item["id"]: item.get("version") for item in registry}
    if (
        len(versions) != len(registry)
        or (HOSTS.keys() | OBSERVE.keys() | CHANNELS.keys()) - versions.keys()
    ):
        raise ValueError("duplicate or unknown integration")
    # DSH publishes its mock under a different dist-tag. It MUST match the CLI.
    cli, mock = HOSTS["deepseek-harness"]
    keys = sorted(
        (
            set(OBSERVE.values())
            | set(CHANNELS.values())
            | {p for group in HOSTS.values() for p in group}
        )
        - {mock}
    )
    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        releases = dict(zip(keys, pool.map(lookup, keys)))
    releases[mock] = (
        lookup(mock, releases[cli]["version"])
        if "version" in releases[cli]
        else {"error": "MissingCLI"}
    )
    return dict(
        schema=1,
        created=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        commit=os.getenv("GITHUB_SHA"),
        registry=versions,
        releases=releases,
        controls={host: baseline(host) for host in HOSTS},
    )


def digest(plan):
    return hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()


if __name__ == "__main__":
    plan = freeze()
    Path("plan.json").write_text(json.dumps(plan, indent=2))
    print(
        "Unavailable:", [key for key, row in plan["releases"].items() if "error" in row]
    )
    if "GITHUB_OUTPUT" in os.environ:
        with open(os.environ["GITHUB_OUTPUT"], "a") as output:
            print("hosts=" + json.dumps(list(HOSTS)), file=output)
            print("digest=" + digest(plan), file=output)
