"""Run one side of a comparison on a disposable runner, never a shared profile."""

import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time

from watch import DIRS, HERE, HOSTS, baseline, checked, digest, read


def install(host, candidate, run):
    if host == "openhands":
        if candidate:
            sdk = candidate["pypi:openhands-sdk"]
            spec = "openhands-sdk==" + checked(sdk["version"])
            with tempfile.TemporaryDirectory() as tmp:
                req = Path(tmp) / "sdk.txt"
                req.write_text(
                    spec
                    + "".join(
                        " --hash=sha256:" + checked(h, "[a-f0-9]{64}")
                        for h in sdk["hashes"]
                    )
                )
                run(
                    sys.executable,
                    "-m",
                    "pip",
                    "install",
                    "--only-binary=:all:",
                    "--no-deps",
                    "--require-hashes",
                    "-r",
                    req,
                )
                run(sys.executable, "-m", "pip", "install", spec)
        else:
            run(sys.executable, "-m", "pip", "install", "-r", "requirements.txt")
        return
    folder = HERE / DIRS.get(host, "")
    files = [folder / name for name in ("package.json", "package-lock.json")]
    originals = [p.read_bytes() for p in files]
    try:
        if candidate:
            manifest = read(files[0])
            for key, package in candidate.items():
                manifest["dependencies"][key] = checked(package["version"])
            files[0].write_text(json.dumps(manifest))
            run(
                "npm",
                "install",
                "--package-lock-only",
                "--ignore-scripts",
                "--no-audit",
                cwd=folder,
            )
            locked = read(files[1])["packages"]
            for key, package in candidate.items():
                entry = locked["node_modules/" + key]
                if (
                    entry["integrity"] != package["integrity"]
                    or entry["version"] != package["version"]
                ):
                    raise ValueError("frozen release mismatch")
        run("npm", "ci", "--ignore-scripts", "--no-audit", cwd=folder)
        if host == "deepseek-harness":
            run("node", "node_modules/pnpm/install.js", cwd=folder)
        if host in ("claude-code", "opencode"):
            run("npm", "rebuild", HOSTS[host][0], "--offline")
    finally:
        if candidate:
            for path, original in zip(files, originals):
                path.write_bytes(original)


def probe(plan, host, lane):
    if plan["controls"][host] != baseline(host):
        raise ValueError("checkout does not match plan")
    targets = {p: plan["releases"][p] for p in HOSTS[host]} if lane == "latest" else {}
    if any("error" in row for row in targets.values()):
        return "unresolved"
    stage = "install"
    with tempfile.TemporaryDirectory() as tmp:

        def run(*cmd, cwd=HERE):
            env = {
                "HOME": tmp,
                "PATH": os.environ["PATH"],
                "CI": "true",
                "LANG": "en_US.UTF-8",
            }
            print(stage, cmd[0], flush=True)
            with subprocess.Popen(
                cmd, cwd=cwd, env=env, start_new_session=True
            ) as proc:
                try:
                    if proc.wait(timeout=240):
                        raise subprocess.CalledProcessError(proc.returncode, cmd)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
                    raise

        try:
            install(host, targets, run)
            stage = "smoke"
            if host == "deepseek-harness":
                run("sh", "dsh/smoke.sh")
            elif host == "pi":
                run("node", "pi/smoke.mjs")
            else:
                tool = {"codex-cli": "codex", "claude-code": "claude"}.get(host, host)
                run(sys.executable, "smoke.py", tool)
        except subprocess.TimeoutExpired:
            return stage + "-timeout"
        except subprocess.CalledProcessError:
            return stage + "-failed"
        except (KeyError, ValueError):
            return "invalid-lock"
    return "pass"


if __name__ == "__main__":
    host, lane = sys.argv[1:]
    if host not in HOSTS or lane not in ("latest", "locked"):
        sys.exit("invalid target")
    plan = read(Path("plan.json"))
    started = time.monotonic()
    result = probe(plan, host, lane)
    receipt = dict(
        host=host,
        lane=lane,
        plan=digest(plan),
        result=result,
        seconds=int(time.monotonic() - started),
    )
    Path(f"{host}-{lane}.json").write_text(json.dumps(receipt))
    print(result)
    sys.exit(result != "pass")
