#!/usr/bin/env python3
"""Keep the Bridge reminder embedded in standalone hook packages."""

import argparse
import json
import re
import runpy
import shlex
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TARGETS = {
    "bridge-host-hook.py": ("nowledge-mem-codebuddy-plugin/hooks",),
    "bridge-host-hook.sh": ("nowledge-mem-codebuddy-plugin/hooks",),
    "agent-bridge-startup.mjs": (
        "nowledge-mem-cursor-plugin/hooks",
        "nowledge-mem-droid-plugin/hooks",
        "nowledge-mem-opencode-plugin/src",
        "nowledge-mem-amp-plugin/src",
        "nowledge-mem-alma-plugin",
        "nowledge-mem-openclaw-plugin/src/hooks",
        "nowledge-mem-pi-package/extensions",
        "nowledge-mem-workbuddy-plugin/scripts",
        "shared/hooks/adapters/mimo-code",
    ),
    "agent-bridge-notices.mjs": (
        "shared/hooks/adapters/minimax-code",
        "nowledge-mem-cursor-plugin/hooks",
        "nowledge-mem-droid-plugin/hooks",
        "nowledge-mem-opencode-plugin/src",
        "nowledge-mem-amp-plugin/src",
        "nowledge-mem-alma-plugin",
        "nowledge-mem-openclaw-plugin/src/hooks",
        "nowledge-mem-pi-package/extensions",
        "nowledge-mem-workbuddy-plugin/scripts",
        "shared/hooks/adapters/mimo-code",
    ),
    "bridge-windows-command.mjs": (
        "shared/hooks/adapters/minimax-code",
        "nowledge-mem-cursor-plugin/hooks",
        "nowledge-mem-droid-plugin/hooks",
        "nowledge-mem-opencode-plugin/src",
        "nowledge-mem-amp-plugin/src",
        "nowledge-mem-alma-plugin",
        "nowledge-mem-openclaw-plugin/src/hooks",
        "nowledge-mem-pi-package/extensions",
        "nowledge-mem-workbuddy-plugin/scripts",
        "shared/hooks/adapters/mimo-code",
    ),
    "agent-bridge-startup.d.mts": (
        "nowledge-mem-amp-plugin/src",
        "nowledge-mem-opencode-plugin/src",
        "nowledge-mem-pi-package/extensions",
    ),
    "agent-bridge-notices.d.mts": (
        "nowledge-mem-amp-plugin/src",
        "nowledge-mem-opencode-plugin/src",
        "nowledge-mem-pi-package/extensions",
    ),
    "bridge-windows-command.d.mts": (
        "nowledge-mem-amp-plugin/src",
        "nowledge-mem-opencode-plugin/src",
        "nowledge-mem-pi-package/extensions",
    ),
    "agent_bridge_startup.py": (
        "nowledge-mem-muse-code-connector/hooks",
        "nowledge-mem-codebuddy-plugin/hooks",
        "nowledge-mem-copilot-cli-plugin/hooks",
        "nowledge-mem-dim-plugin/scripts",
        "nowledge-mem-openhands-plugin/hooks",
        "nowledge-mem-proma-plugin/hooks",
        "nowledge-mem-bub-plugin/src/nowledge_mem_bub",
        "nowledge-mem-hermes",
        "nowledge-mem-icode-plugin/hooks",
        "nowledge-mem-kimi-code-plugin/scripts",
        "nowledge-mem-kimi-work-connector/scripts",
    ),
    "agent_bridge_notices.py": (
        "nowledge-mem-muse-code-connector/hooks",
        "nowledge-mem-codebuddy-plugin/hooks",
        "nowledge-mem-copilot-cli-plugin/hooks",
        "nowledge-mem-dim-plugin/scripts",
        "nowledge-mem-openhands-plugin/hooks",
        "nowledge-mem-proma-plugin/hooks",
        "nowledge-mem-bub-plugin/src/nowledge_mem_bub",
        "nowledge-mem-hermes",
        "nowledge-mem-icode-plugin/hooks",
        "nowledge-mem-kimi-code-plugin/scripts",
        "nowledge-mem-kimi-work-connector/scripts",
    ),
    "nmem_bridge_notice.py": (
        "nowledge-mem-codebuddy-plugin/hooks",
        "nowledge-mem-copilot-cli-plugin/hooks",
        "nowledge-mem-dim-plugin/scripts",
        "nowledge-mem-openhands-plugin/hooks",
        "nowledge-mem-proma-plugin/hooks",
        "nowledge-mem-bub-plugin/src/nowledge_mem_bub",
        "nowledge-mem-hermes",
        "nowledge-mem-icode-plugin/hooks",
        "nowledge-mem-kimi-code-plugin/scripts",
        "nowledge-mem-kimi-work-connector/scripts",
    ),
    "kimi-bridge-startup.py": (
        "nowledge-mem-kimi-code-plugin/scripts",
        "nowledge-mem-kimi-work-connector/scripts",
    ),
}

SHELL_HOSTS = (
    "nowledge-mem-codebuddy-plugin/hooks/hooks.json",
)
DEVIN_LOCAL_CONFIG = "nowledge-mem-devin-plugin/hooks/bridge-local.json"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()

    valid = True
    # These packages load the Pi extension but discover skills in their own roots.
    pi_skill = (ROOT / "nowledge-mem-pi-package/skills/bridge/SKILL.md").read_text(encoding="utf-8")
    for directory, host, slug in (
        ("nowledge-mem-omp-plugin", "OMP", "omp"),
        ("nowledge-mem-step-code", "Step Code", "step-code"),
    ):
        target = ROOT / directory / "skills/bridge/SKILL.md"
        text = re.sub(r"\bPi\b", host, pi_skill)
        text += f"\n[Host setup](https://mem.nowledge.co/docs/integrations/{slug})\n"
        if args.write:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        if not target.is_file() or target.read_text(encoding="utf-8") != text:
            print(f"Stale Bridge skill: {target.relative_to(ROOT)}")
            valid = False

    for name, directories in TARGETS.items():
        content = Path(__file__).with_name(name).read_bytes()
        for directory in directories:
            target = ROOT / directory / name
            if args.write:
                target.write_bytes(content)
            if not target.is_file() or target.read_bytes() != content:
                print(f"Stale Bridge startup helper: {target.relative_to(ROOT)}")
                valid = False
    guidance = runpy.run_path(str(Path(__file__).with_name("agent_bridge_startup.py")))["_GUIDANCE"]
    droid_guidance = ROOT / "nowledge-mem-droid-plugin/hooks/bridge-startup.txt"
    if args.write:
        droid_guidance.write_text(guidance + "\n", encoding="utf-8")
    if not droid_guidance.is_file() or droid_guidance.read_text(encoding="utf-8") != guidance + "\n":
        print(f"Stale Bridge startup guidance: {droid_guidance.relative_to(ROOT)}")
        valid = False
    command = (
        'case "${NMEM_BRIDGE_INBOX_ON_START:-}" in '
        '0|[Ff][Aa][Ll][Ss][Ee]|[Nn][Oo]|[Oo][Ff][Ff]) exit 0 ;; esac; '
        'case "${NMEM_AGENT_CONTEXT:-}" in *[![:space:]]*) '
        f"printf '%s\\n' {shlex.quote(guidance)} ;; esac"
    )
    hook_group = {
        "matcher": "startup|resume",
        "hooks": [{"type": "command", "command": command, "timeout": 5}],
    }
    for filename in SHELL_HOSTS:
        path = ROOT / filename
        data = json.loads(path.read_text(encoding="utf-8"))
        groups = data["hooks"]["SessionStart"]
        packaged = [group for group in groups if any(
            'NMEM_BRIDGE_INBOX_ON_START' in hook.get("command", "") for hook in group["hooks"]
        )]
        if packaged != [hook_group]:
            if args.write:
                groups[:] = [group for group in groups if group not in packaged]
                groups.append(hook_group)
                path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            else:
                print(f"Stale Bridge startup command: {filename}")
                valid = False
    response = json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": guidance,
        },
    })
    devin_hook = {
        "SessionStart": [{
            "hooks": [{
                "type": "command",
                "command": command.replace(shlex.quote(guidance), shlex.quote(response)),
                "timeout": 5,
            }],
        }],
    }
    devin_path = ROOT / DEVIN_LOCAL_CONFIG
    if args.write:
        devin_path.parent.mkdir(parents=True, exist_ok=True)
        devin_path.write_text(json.dumps(devin_hook, indent=2) + "\n", encoding="utf-8")
    if not devin_path.is_file() or json.loads(devin_path.read_text(encoding="utf-8")) != devin_hook:
        print(f"Stale Bridge startup command: {DEVIN_LOCAL_CONFIG}")
        valid = False
    # MiniMax strips custom environment variables before it runs command hooks.
    minimax_context = (
        "Check the agent shell for a nonblank, approved NMEM_AGENT_CONTEXT (unless disabled with "
        "NMEM_BRIDGE_INBOX_ON_START=0) before performing any Bridge operation. Skip the inbox if missing or disabled.\n"
        + guidance
    )
    minimax_payload = json.dumps({
        "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": minimax_context},
    }, separators=(",", ":"))
    minimax_script = (
        "// Generated by shared/hooks/sync-bridge-startup.py.\n"
        "import {bridgeSessionHint, readBridgeHookInput} from './agent-bridge-notices.mjs'\n"
        "const event = readBridgeHookInput()\n"
        f"const output = {minimax_payload}\n"
        "if (!event.agent_id && !event.agent_type && event.hook_event_name === 'SessionStart') {\n"
        "  const hint = bridgeSessionHint('minimax', event.session_id)\n"
        "  if (hint) output.hookSpecificOutput.additionalContext += '\\n' + hint\n"
        "    + ' Before subscribing, verify ~/.nowledge-mem/bridge-hooks/minimax-notices exists and the default CLI profile matches the approved Context; otherwise stop. MiniMax hooks cannot see custom shell settings.'\n"
        "    + ' Native Cloud preparation requires a separate explicit request. Verify the approved NMEM_AGENT_CONTEXT, Agent and Space first. Stop if missing or mismatched. Use NMEM_CLI_PATH if configured, otherwise nmem, with --json --agent-context=<approved-context> bridge session --host=minimax --session-id=<session_id> prepare --cloud-only. Pass both values as literal arguments, never as shell code. Never retry without the Context.'\n"
        "}\n"
        "if (!event.agent_id && !event.agent_type) process.stdout.write(JSON.stringify(output))\n"
    )
    minimax_path = ROOT / "shared/hooks/adapters/minimax-code/session-start.mjs"
    if args.write:
        minimax_path.write_text(minimax_script, encoding="utf-8")
    if not minimax_path.is_file() or minimax_path.read_text(encoding="utf-8") != minimax_script:
        print(f"Stale Bridge startup command: {minimax_path.relative_to(ROOT)}")
        valid = False
    return 0 if valid else 1


if __name__ == "__main__":
    raise SystemExit(main())
