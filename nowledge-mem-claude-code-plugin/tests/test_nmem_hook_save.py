import importlib.util
import hashlib
import json
import os
import shlex
import subprocess
import sys
import time
from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import ANY, patch

import pytest


SCRIPT_PATH = Path(__file__).parent.parent / "scripts" / "nmem-hook-save.py"

spec = importlib.util.spec_from_file_location("nmem_hook_save", SCRIPT_PATH)
nmem_hook_save = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(nmem_hook_save)


def test_capture_uses_the_same_explicit_cli_path_as_reads():
    with patch.dict(os.environ, {"NMEM_CLI_PATH": "/custom bin/nmem"}), \
         patch.object(nmem_hook_save.shutil, "which", return_value="/custom bin/nmem") as which:
        assert nmem_hook_save._nmem_command() == "/custom bin/nmem"
    which.assert_called_once_with("/custom bin/nmem")


def test_invalid_explicit_cli_path_does_not_switch_clients():
    with patch.dict(os.environ, {"NMEM_CLI_PATH": "/missing/nmem"}), \
         patch.object(nmem_hook_save.shutil, "which", return_value=None) as which:
        assert nmem_hook_save._nmem_command() is None
    which.assert_called_once_with("/missing/nmem")


def test_build_command_uses_unix_nmem_directly(tmp_path):
    command = nmem_hook_save._build_command(
        "/usr/local/bin/nmem",
        {"session_id": " claude-session ", "cwd": str(tmp_path)},
    )

    assert command == [
        "/usr/local/bin/nmem",
        "--json",
        "t",
        "capture",
        "--from",
        "claude-code",
        "--session-id",
        "claude-session",
        "--project",
        str(tmp_path.resolve()),
    ]


def test_build_command_adds_space_from_environment(tmp_path):
    with patch.dict(os.environ, {"NMEM_SPACE": "Research Lane"}):
        command = nmem_hook_save._build_command(
            "/usr/local/bin/nmem",
            {"session_id": "session-1", "cwd": str(tmp_path)},
        )

    assert "--space" in command
    assert command[command.index("--space") + 1] == "research lane"


def test_build_command_never_derives_space_from_git(tmp_path):
    # Space is user-owned: inside a git repo but with no explicit $NMEM_SPACE,
    # the hook must NOT derive a repo-named space. The old git-basename
    # derivation surfaced auto-created spaces the user never made (e.g. reading
    # an open-source repo spawned a space). No --space => default space.
    project = tmp_path / "ExampleRepo"
    project.mkdir()
    subdir = project / "subdir"
    subdir.mkdir()
    with patch.dict(os.environ, {"NMEM_SPACE": ""}):
        nmem_hook_save.subprocess.run(
            ["git", "init", "-q"],
            cwd=str(project),
            check=True,
        )
        command = nmem_hook_save._build_command(
            "/usr/local/bin/nmem",
            {"session_id": "session-1", "cwd": str(subdir)},
        )

    assert "--space" not in command


def test_build_command_omits_space_outside_git_when_no_override(tmp_path):
    with patch.dict(os.environ, {"NMEM_SPACE": ""}):
        command = nmem_hook_save._build_command(
            "/usr/local/bin/nmem",
            {"session_id": "session-1", "cwd": str(tmp_path)},
        )

    assert "--space" not in command


def test_build_command_accepts_camel_case_claude_hook_payload(tmp_path):
    command = nmem_hook_save._build_command(
        "/usr/local/bin/nmem",
        {"sessionId": " camel-session ", "cwd": str(tmp_path)},
    )

    assert "--session-id" in command
    assert command[command.index("--session-id") + 1] == "camel-session"
    assert "--project" in command
    assert command[command.index("--project") + 1] == str(tmp_path.resolve())


def test_build_command_accepts_nested_claude_hook_payload(tmp_path):
    command = nmem_hook_save._build_command(
        "/usr/local/bin/nmem",
        {"data": {"input": {"sessionId": "nested-session", "cwd": str(tmp_path)}}},
    )

    assert "--session-id" in command
    assert command[command.index("--session-id") + 1] == "nested-session"
    assert "--project" in command
    assert command[command.index("--project") + 1] == str(tmp_path.resolve())


def test_build_command_uses_grok_runtime_env(tmp_path):
    with patch.dict(
        os.environ,
        {
            "GROK_SESSION_ID": "grok-session",
            "GROK_WORKSPACE_ROOT": str(tmp_path),
            "GROK_HOOK_EVENT": "Stop",
            "NMEM_SPACE": "",
        },
    ):
        command = nmem_hook_save._build_command("/usr/local/bin/nmem", {})

    assert "--from" in command
    assert command[command.index("--from") + 1] == "grok"
    assert "--session-id" in command
    assert command[command.index("--session-id") + 1] == "grok-session"
    assert "--project" in command
    assert command[command.index("--project") + 1] == str(tmp_path.resolve())


def test_build_command_uses_grok_runtime_from_plugin_root_only(tmp_path):
    with patch.dict(
        os.environ,
        {
            "GROK_PLUGIN_ROOT": str(tmp_path / "plugin"),
            "GROK_SESSION_ID": "",
            "GROK_WORKSPACE_ROOT": "",
            "GROK_HOOK_EVENT": "",
            "NMEM_SPACE": "",
        },
    ):
        command = nmem_hook_save._build_command(
            "/usr/local/bin/nmem",
            {"session_id": "plugin-root-session", "cwd": str(tmp_path)},
        )

    assert "--from" in command
    assert command[command.index("--from") + 1] == "grok"
    assert "--session-id" in command
    assert command[command.index("--session-id") + 1] == "plugin-root-session"


def test_build_command_uses_grok_runtime_from_claude_compat_plugin_root(tmp_path):
    plugin_root = tmp_path / ".grok" / "installed-plugins" / "nowledge-mem-claude-code-plugin"
    with patch.dict(
        os.environ,
        {
            "CLAUDE_PLUGIN_ROOT": str(plugin_root),
            "GROK_PLUGIN_ROOT": "",
            "GROK_SESSION_ID": "",
            "GROK_WORKSPACE_ROOT": "",
            "GROK_HOOK_EVENT": "",
            "NMEM_SPACE": "",
        },
    ):
        command = nmem_hook_save._build_command(
            "/usr/local/bin/nmem",
            {"session_id": "grok-compat-session", "cwd": str(tmp_path)},
        )

    assert "--from" in command
    assert command[command.index("--from") + 1] == "grok"
    assert "--session-id" in command
    assert command[command.index("--session-id") + 1] == "grok-compat-session"


def test_build_command_resolves_project_symlink(tmp_path):
    real_project = tmp_path / "real-project"
    real_project.mkdir()
    linked_project = tmp_path / "linked-project"
    linked_project.symlink_to(real_project, target_is_directory=True)

    command = nmem_hook_save._build_command(
        "/usr/local/bin/nmem",
        {"session_id": "symlink-session", "cwd": str(linked_project)},
    )

    assert "--project" in command
    assert command[command.index("--project") + 1] == str(real_project.resolve())


def test_build_command_wraps_windows_cmd_for_wsl_bridge():
    with patch.object(nmem_hook_save.sys, "platform", "linux"):
        command = nmem_hook_save._build_command(
            "/mnt/c/Users/Alice/AppData/Roaming/npm/nmem.cmd",
            {"session_id": "session-1"},
        )

    assert command[:3] == ["cmd.exe", "/s", "/c"]
    assert "C:\\Users\\Alice\\AppData\\Roaming\\npm\\nmem.cmd" in command[3]
    assert "/mnt/c/" not in command[3]
    assert "--json" in command[3]
    assert "--session-id session-1" in command[3]


def test_build_command_preserves_spaces_in_windows_cmd_path():
    # WSL interop path: a POSIX Python invoking a Windows .cmd shim.
    with patch.object(nmem_hook_save.sys, "platform", "linux"):
        command = nmem_hook_save._build_command(
            r"C:\Users\Alice\AppData\Local\Nowledge Mem CLI\bin\nmem.cmd",
            {"session_id": "session-with-spaces"},
        )

    assert command[:3] == ["cmd.exe", "/s", "/c"]
    assert command[3].startswith(
        r'""C:\Users\Alice\AppData\Local\Nowledge Mem CLI\bin\nmem.cmd"'
    )
    assert command[3].endswith('"')
    assert "--session-id session-with-spaces" in command[3]


def test_build_command_converts_wsl_project_path_for_windows_cmd():
    with patch.object(nmem_hook_save.shutil, "which", return_value=None), \
        patch.object(nmem_hook_save.sys, "platform", "linux"), \
        patch.dict(nmem_hook_save.os.environ, {"WSL_DISTRO_NAME": "Ubuntu"}):
        command = nmem_hook_save._build_command(
            "/mnt/c/Users/Alice/AppData/Roaming/npm/nmem.cmd",
            {"session_id": "session-1", "cwd": "/home/alice/project"},
        )

    assert command[:3] == ["cmd.exe", "/s", "/c"]
    assert "\\\\wsl.localhost\\Ubuntu\\home\\alice\\project" in command[3]
    assert "--project /home/alice/project" not in command[3]


def test_native_windows_cmd_shim_uses_verbatim_cmd_command():
    # A list would let Python CRT-quote the cmd text, which cmd.exe rejects.
    with patch.object(nmem_hook_save.sys, "platform", "win32"), \
        patch.dict(nmem_hook_save.os.environ, {"COMSPEC": "C:\\Windows\\System32\\cmd.exe"}):
        command = nmem_hook_save._build_nmem_command(
            "C:/Users/Alice/Nowledge Mem CLI/bin/nmem.cmd",
            "--json", "t", "capture-status", "--queue-key", "queue 1",
        )

    assert isinstance(command, str)
    assert command.startswith("C:\\Windows\\System32\\cmd.exe /d /v:off /s /c ")
    assert "C:\\Users\\Alice\\Nowledge^ Mem^ CLI\\bin\\nmem.cmd" in command
    assert '\\"' not in command


def test_run_capture_retries_until_nmem_acknowledges_enqueue():
    calls = [
        CompletedProcess(["nmem"], 0, stdout='{"status":"success"}', stderr=""),
        CompletedProcess(
            ["nmem"],
            0,
            stdout='{"status":"enqueued"}',
            stderr="",
        ),
    ]

    with patch.object(nmem_hook_save, "SAVE_RETRY_DELAYS_SECONDS", (0.0, 0.0)), \
        patch.object(nmem_hook_save.subprocess, "run", side_effect=calls) as run:
        captured, returncode, stderr = nmem_hook_save._run_capture_with_retries(
            ["/usr/local/bin/nmem", "--json", "t", "save"]
        )

    assert captured == {"status": "enqueued"}
    assert returncode == 0
    assert stderr == ""
    assert run.call_count == 2


def test_run_command_hides_child_console_on_windows():
    proc = CompletedProcess(["nmem"], 0, stdout='{"results":[]}', stderr="")

    with patch.object(nmem_hook_save.sys, "platform", "win32"), \
        patch.object(nmem_hook_save.subprocess, "run", return_value=proc) as run:
        nmem_hook_save._run_command(["nmem.cmd", "--version"], 5)

    assert run.call_args.kwargs["creationflags"] == 0x08000000


def test_run_command_does_not_pass_windows_creationflags_on_posix():
    proc = CompletedProcess(["nmem"], 0, stdout='{"results":[]}', stderr="")

    with patch.object(nmem_hook_save.sys, "platform", "darwin"), \
        patch.object(nmem_hook_save.subprocess, "run", return_value=proc) as run:
        nmem_hook_save._run_command(["nmem", "--version"], 5)

    assert "creationflags" not in run.call_args.kwargs


def test_background_dispatch_returns_one_worker_for_overlapping_stops(tmp_path):
    state_root = tmp_path / "hook-state"
    first = {"session_id": "session-1", "transcript_path": "/tmp/one.jsonl"}
    second = {
        "session_id": "session-1",
        "transcript_path": "/tmp/one.jsonl",
        "cwd": "/tmp/project",
    }

    with patch.object(nmem_hook_save, "_background_state_root", return_value=state_root), \
        patch.object(nmem_hook_save.subprocess, "Popen") as popen:
        nmem_hook_save._dispatch_background_capture(first, "stop")
        nmem_hook_save._dispatch_background_capture(second, "stop")
        assert popen.call_count == 1
        key = nmem_hook_save._background_session_key(first)
        assert nmem_hook_save._background_lease_path(key).exists()
        assert len(list(nmem_hook_save._background_queue_dir(key).glob("*.json"))) == 2


def test_background_worker_coalesces_to_latest_session_payload(tmp_path):
    state_root = tmp_path / "hook-state"
    first = {"session_id": "session-1", "transcript_path": "/tmp/one.jsonl"}
    second = {
        "session_id": "session-1",
        "transcript_path": "/tmp/one.jsonl",
        "turn": "latest",
    }
    key = nmem_hook_save._background_session_key(first)

    with patch.object(nmem_hook_save, "_background_state_root", return_value=state_root), \
        patch.object(nmem_hook_save.subprocess, "Popen"), \
        patch.object(nmem_hook_save, "_capture_payload", return_value=0) as capture:
        nmem_hook_save._dispatch_background_capture(first, "stop")
        nmem_hook_save._enqueue_background_payload(key, second)
        lease_token = nmem_hook_save._background_lease_path(key).read_text().split()[0]
        assert nmem_hook_save._drain_background_capture(key, "stop", lease_token) == 0
        capture.assert_called_once_with(
            "stop",
            second,
            heartbeat=ANY,
            confirm_seconds=nmem_hook_save.BACKGROUND_CONFIRM_SECONDS,
        )
        assert not nmem_hook_save._background_lease_path(key).exists()
        assert not list(nmem_hook_save._background_queue_dir(key).glob("*.json"))


def test_stale_worker_cannot_release_successor_lease(tmp_path):
    state_root = tmp_path / "hook-state"
    key = "session-key"

    with patch.object(nmem_hook_save, "_background_state_root", return_value=state_root):
        first_token = nmem_hook_save._claim_background_worker(key)
        assert first_token is not None
        lease = nmem_hook_save._background_lease_path(key)
        stale_at = time.time() - nmem_hook_save.BACKGROUND_LEASE_STALE_SECONDS - 1
        os.utime(lease, (stale_at, stale_at))
        second_token = nmem_hook_save._claim_background_worker(key)
        assert second_token is not None
        assert second_token != first_token

        nmem_hook_save._release_background_worker(key, first_token)
        assert lease.exists()
        assert nmem_hook_save._background_lease_owned(key, second_token)

        nmem_hook_save._release_background_worker(key, second_token)
        assert not lease.exists()


def test_background_spawn_is_detached_on_windows():
    with patch.object(nmem_hook_save.sys, "platform", "win32"):
        kwargs = nmem_hook_save._background_spawn_kwargs(object())

    assert kwargs["creationflags"] == 0x08000208
    assert "start_new_session" not in kwargs


def test_background_spawn_starts_new_session_on_posix():
    with patch.object(nmem_hook_save.sys, "platform", "darwin"):
        kwargs = nmem_hook_save._background_spawn_kwargs(object())

    assert kwargs["start_new_session"] is True
    assert "creationflags" not in kwargs


def test_stop_detach_reads_stdin_before_dispatch():
    payload = {"session_id": "session-1", "transcript_path": "/tmp/one.jsonl"}
    argv = ["nmem-hook-save.py", "--event", "stop", "--detach"]

    with patch.object(nmem_hook_save.sys, "argv", argv), \
        patch.object(nmem_hook_save.sys, "stdin") as stdin, \
        patch.object(nmem_hook_save, "_dispatch_background_capture") as dispatch:
        stdin.read.return_value = json.dumps(payload)
        assert nmem_hook_save.main() == 0

    dispatch.assert_called_once_with(payload, "stop")


def test_session_end_detach_reads_stdin_before_dispatch():
    payload = {"session_id": "grok-session", "cwd": "/tmp/grok-project"}
    argv = ["nmem-hook-save.py", "--event", "session-end", "--detach"]

    with patch.object(nmem_hook_save.sys, "argv", argv), \
        patch.object(nmem_hook_save.sys, "stdin") as stdin, \
        patch.object(nmem_hook_save, "_dispatch_background_capture") as dispatch:
        stdin.read.return_value = json.dumps(payload)
        assert nmem_hook_save.main() == 0

    dispatch.assert_called_once_with(
        {**payload, nmem_hook_save.PAYLOAD_BOUNDARY_KEY: "session_end"}, "session-end"
    )


def test_subagent_stop_detach_reads_stdin_before_dispatch():
    payload = {"session_id": "grok-subagent-session", "cwd": "/tmp/grok-project"}
    argv = ["nmem-hook-save.py", "--event", "subagent-stop", "--detach"]

    with patch.object(nmem_hook_save.sys, "argv", argv), \
        patch.object(nmem_hook_save.sys, "stdin") as stdin, \
        patch.object(nmem_hook_save, "_dispatch_background_capture") as dispatch:
        stdin.read.return_value = json.dumps(payload)
        assert nmem_hook_save.main() == 0

    dispatch.assert_called_once_with(payload, "subagent-stop")


def test_run_capture_reports_uncaptured_when_transcript_never_flushes():
    proc = CompletedProcess(["nmem"], 0, stdout='{"results":[]}', stderr="")

    with patch.object(nmem_hook_save, "SAVE_RETRY_DELAYS_SECONDS", (0.0, 0.0)), \
        patch.object(nmem_hook_save.subprocess, "run", return_value=proc):
        captured, returncode, stderr = nmem_hook_save._run_capture_with_retries(
            ["/usr/local/bin/nmem", "--json", "t", "save"]
        )

    assert captured is None
    assert returncode == 0
    assert stderr == ""


def test_run_capture_reports_json_stdout_errors():
    proc = CompletedProcess(
        ["nmem"],
        1,
        stdout='{"error":"path_not_found","path":"/missing"}',
        stderr="",
    )

    with patch.object(nmem_hook_save, "SAVE_RETRY_DELAYS_SECONDS", (0.0,)), \
        patch.object(nmem_hook_save.subprocess, "run", return_value=proc):
        captured, returncode, stderr = nmem_hook_save._run_capture_with_retries(
            ["/usr/local/bin/nmem", "--json", "t", "save"]
        )

    assert captured is None
    assert returncode == 1
    assert "path_not_found" in stderr


def test_build_command_requires_exact_session_identity():
    with patch.dict(os.environ, {"GROK_SESSION_ID": ""}):
        assert nmem_hook_save._build_command("nmem", {}) == []


def test_extract_skill_outcomes_from_claude_tool_use_pair(tmp_path):
    transcript = tmp_path / "claude-transcript.jsonl"
    transcript.write_text(
        "\n".join(
            [
                json_line(
                    {
                        "message": {
                            "content": [
                                {
                                    "type": "tool_use",
                                    "id": "toolu_1",
                                    "name": "mcp__nowledge-mem__find_skills",
                                    "input": {"query": "optimize UI"},
                                }
                            ]
                        }
                    }
                ),
                json_line(
                    {
                        "message": {
                            "content": [
                                {
                                    "type": "tool_result",
                                    "tool_use_id": "toolu_1",
                                    "content": json_line(
                                        {
                                            "skills": [
                                                {
                                                    "id": "skill-bravo",
                                                    "version": 7,
                                                    "name": "Bravo",
                                                }
                                            ]
                                        }
                                    ),
                                }
                            ]
                        }
                    }
                ),
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    assert nmem_hook_save.extract_skill_outcomes_from_file(str(transcript)) == [
        ("skill-bravo", "7")
    ]


def test_extract_skill_outcomes_defaults_missing_version_to_v1(tmp_path):
    transcript = tmp_path / "claude-transcript-v1.jsonl"
    transcript.write_text(
        json_line(
            {
                "type": "mcp_tool_call_end",
                "server": "nowledge-mem",
                "tool": "find_skills",
                "result": {
                    "matches": [
                        {
                            "id": "skill-bravo",
                            "name": "Bravo",
                            "title": "Bravo Skill",
                            "description": "A managed skill",
                        }
                    ]
                },
            }
        )
        + "\n",
        encoding="utf-8",
    )

    assert nmem_hook_save.extract_skill_outcomes_from_file(str(transcript)) == [
        ("skill-bravo", "1")
    ]


def test_extract_skill_outcomes_ignores_non_skill_style_ids(tmp_path):
    transcript = tmp_path / "claude-transcript-non-skill-id.jsonl"
    transcript.write_text(
        json_line(
            {
                "type": "mcp_tool_call_end",
                "server": "nowledge-mem",
                "tool": "find_skills",
                "result": {
                    "matches": [
                        {
                            "skill_id": "bravo",
                            "version": "7",
                            "name": "Bravo",
                        }
                    ]
                },
            }
        )
        + "\n",
        encoding="utf-8",
    )

    assert nmem_hook_save.extract_skill_outcomes_from_file(str(transcript)) == []


def test_acknowledged_capture_does_not_grade_discovery(tmp_path):
    transcript = tmp_path / "claude-transcript.jsonl"
    transcript.write_text(
        json_line(
            {
                "type": "mcp_tool_call_end",
                "server": "nowledge-mem",
                "tool": "find_skills",
                "result": {
                    "matches": [
                        {"skill_id": "skill-bravo", "version": "7", "name": "Bravo"}
                    ]
                },
            }
        )
        + "\n",
        encoding="utf-8",
    )
    payload = {"session_id": "claude-session", "transcript_path": str(transcript)}
    with patch.object(nmem_hook_save, "_wait_for_capture", return_value=("acknowledged", {}, None)), \
         patch.object(nmem_hook_save, "_record_capture_outcome") as record, \
         patch.object(nmem_hook_save, "_run_command") as run:
        for _ in range(2):
            assert nmem_hook_save._complete_capture("stop", payload, "nmem", "key", None, None) == 0
        assert record.call_count == 2
        run.assert_not_called()


def json_line(value):
    import json

    return json.dumps(value, separators=(",", ":"))


def expected_background_key(runtime, **identity):
    encoded = json.dumps(
        {"runtime": runtime, **identity},
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def test_build_command_prefers_claude_project_dir_over_payload_cwd(tmp_path):
    project = tmp_path / "project"
    grok_workspace = tmp_path / "grok-workspace"
    subdir = project / "deep" / "subdir"
    subdir.mkdir(parents=True)
    grok_workspace.mkdir()

    with patch.dict(
        os.environ,
        {
            "CLAUDE_PROJECT_DIR": str(project),
            "GROK_WORKSPACE_ROOT": str(grok_workspace),
        },
    ), patch.object(nmem_hook_save, "_host_runtime", return_value="claude-code"):
        command = nmem_hook_save._build_command(
            "/usr/local/bin/nmem",
            {"session_id": "session-1", "cwd": str(subdir)},
        )

    assert command[command.index("--project") + 1] == str(project.resolve())


def test_background_session_key_prefers_claude_project_dir_over_grok_and_payload_cwd(tmp_path):
    project = tmp_path / "project"
    grok_workspace = tmp_path / "grok-workspace"
    payload_cwd = project / "deep" / "subdir"
    payload_cwd.mkdir(parents=True)
    grok_workspace.mkdir()

    with patch.dict(
        os.environ,
        {
            "CLAUDE_PROJECT_DIR": str(project),
            "GROK_WORKSPACE_ROOT": str(grok_workspace),
        },
    ), patch.object(nmem_hook_save, "_host_runtime", return_value="claude-code"):
        key = nmem_hook_save._background_session_key({"cwd": str(payload_cwd)})

    assert key == expected_background_key("claude-code", cwd=str(project))


def _grok_git_subdirectory_session(tmp_path):
    # Grok Build keys a session by the session cwd (summary.json info.cwd and
    # the hook payload `cwd`), but sets GROK_WORKSPACE_ROOT and its
    # CLAUDE_PROJECT_DIR alias to the git root of that cwd.
    repo = tmp_path / "repo"
    session_cwd = repo / "packages" / "app"
    session_cwd.mkdir(parents=True)
    env = {
        "GROK_SESSION_ID": "grok-subdir-session",
        "GROK_WORKSPACE_ROOT": str(repo),
        "CLAUDE_PROJECT_DIR": str(repo),
        "GROK_HOOK_EVENT": "stop",
        "NMEM_SPACE": "",
    }
    return repo, session_cwd, env


def test_grok_capture_targets_session_cwd_not_git_workspace_root(tmp_path):
    _repo, session_cwd, env = _grok_git_subdirectory_session(tmp_path)

    with patch.dict(os.environ, env):
        command = nmem_hook_save._build_command(
            "/usr/local/bin/nmem",
            {"sessionId": "grok-subdir-session", "cwd": str(session_cwd)},
        )

    assert command[command.index("--from") + 1] == "grok"
    assert command[command.index("--project") + 1] == str(session_cwd.resolve())


def test_grok_background_key_uses_session_cwd_not_git_workspace_root(tmp_path):
    _repo, session_cwd, env = _grok_git_subdirectory_session(tmp_path)

    with patch.dict(os.environ, env):
        key = nmem_hook_save._background_session_key({"cwd": str(session_cwd)})

    assert key == expected_background_key("grok", cwd=str(session_cwd))


def test_grok_capture_falls_back_to_workspace_root_without_payload_cwd(tmp_path):
    repo, _session_cwd, env = _grok_git_subdirectory_session(tmp_path)

    with patch.dict(os.environ, env):
        command = nmem_hook_save._build_command(
            "/usr/local/bin/nmem",
            {"sessionId": "grok-subdir-session"},
        )

    assert command[command.index("--project") + 1] == str(repo.resolve())


def test_build_command_falls_back_to_payload_cwd_without_env(tmp_path):
    with patch.dict(os.environ):
        os.environ.pop("CLAUDE_PROJECT_DIR", None)
        os.environ.pop("GROK_WORKSPACE_ROOT", None)
        command = nmem_hook_save._build_command(
            "/usr/local/bin/nmem",
            {"session_id": "session-1", "cwd": str(tmp_path)},
        )

    assert command[command.index("--project") + 1] == str(tmp_path.resolve())


def test_background_session_key_falls_back_to_payload_cwd_without_env(tmp_path):
    with patch.dict(os.environ), \
        patch.object(nmem_hook_save, "_host_runtime", return_value="claude-code"):
        os.environ.pop("CLAUDE_PROJECT_DIR", None)
        os.environ.pop("GROK_WORKSPACE_ROOT", None)
        key = nmem_hook_save._background_session_key({"cwd": str(tmp_path)})

    assert key == expected_background_key("claude-code", cwd=str(tmp_path))


# A stand-in for the nmem CLI that answers `t capture` like the real queue
# (status=enqueued + queue_key) and replays scripted `t capture-status` states.
FAKE_NMEM = r"""import json, os, sys
from pathlib import Path
args = sys.argv[1:]
with open(os.environ["FAKE_NMEM_LOG"], "a", encoding="utf-8") as log:
    log.write(json.dumps(args) + "\n")
if os.environ.get("FAKE_NMEM_BOUNDARY_LOG"):
    with open(os.environ["FAKE_NMEM_BOUNDARY_LOG"], "a", encoding="utf-8") as log:
        log.write(json.dumps([args[:3], os.environ.get("NMEM_CAPTURE_BOUNDARY")]) + "\n")
plan = json.loads(Path(os.environ["FAKE_NMEM_PLAN"]).read_text(encoding="utf-8"))
if args[:3] == ["--json", "t", "capture"]:
    print(json.dumps(plan.get("enqueue", {"status": "enqueued", "queue_key": "queue-1"})))
    sys.exit(0)
if args[:3] == ["--json", "t", "capture-status"]:
    if "status_exit" in plan:
        print("error: unrecognized subcommand 'capture-status'", file=sys.stderr)
        sys.exit(plan["status_exit"])
    states = plan["statuses"]
    counter = Path(os.environ["FAKE_NMEM_PLAN"] + ".n")
    n = int(counter.read_text()) if counter.exists() else 0
    counter.write_text(str(n + 1))
    print(json.dumps(states[min(n, len(states) - 1)]))
    sys.exit(0)
sys.exit(0)
"""


def _fake_nmem(tmp_path, plan, cli_dir=None):
    cli_dir = cli_dir or tmp_path
    cli_dir.mkdir(parents=True, exist_ok=True)
    script = tmp_path / "fake_nmem.py"
    script.write_text(f"#!{sys.executable}\n" + FAKE_NMEM, encoding="utf-8")
    if os.name == "nt":
        # Native Windows resolves the CLI as a .cmd shim, which the hook runs
        # through cmd.exe (see _build_nmem_command).
        cli = cli_dir / "nmem.cmd"
        cli.write_text(f'@echo off\n"{sys.executable}" "{script}" %*\n', encoding="utf-8")
    else:
        cli = cli_dir / "nmem"
        cli.write_text(script.read_text(encoding="utf-8"), encoding="utf-8")
    cli.chmod(0o755)
    plan_path = tmp_path / "plan.json"
    plan_path.write_text(json.dumps(plan), encoding="utf-8")
    log = tmp_path / "nmem-calls.jsonl"
    env = {
        "NMEM_CLI_PATH": str(cli),
        "FAKE_NMEM_PLAN": str(plan_path),
        "FAKE_NMEM_LOG": str(log),
        "GROK_PLUGIN_DATA": str(tmp_path / "plugin-data"),
    }
    return env, log


def _status(status, pending=0, acknowledgments=()):
    return {
        "status": status,
        "source": "grok",
        "session_id": "grok-subdir-session",
        "pending_count": pending,
        "last_attempt_status": status,
        "acknowledgments": list(acknowledgments),
    }


def _last_capture(tmp_path):
    return json.loads(
        (tmp_path / "plugin-data" / "last-capture.json").read_text(encoding="utf-8")
    )


def _run_grok_capture(tmp_path, plan, event, capsys, cli_dir=None, extra_env=None):
    _repo, session_cwd, grok_env = _grok_git_subdirectory_session(tmp_path)
    env, log = _fake_nmem(tmp_path, plan, cli_dir)
    payload = {"sessionId": "grok-subdir-session", "cwd": str(session_cwd)}
    with patch.dict(os.environ, {**grok_env, **env, **(extra_env or {})}), \
        patch.object(nmem_hook_save, "CAPTURE_STATUS_POLL_SECONDS", 0.0, create=True):
        assert nmem_hook_save._capture_payload(event, payload) == 0
    out = capsys.readouterr()
    assert log.exists(), f"fake nmem never ran; hook stderr: {out.err!r}"
    calls = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    return out, calls


def test_pre_compact_does_not_claim_saved_when_capture_fails(tmp_path, capsys):
    plan = {"statuses": [_status("pending", pending=1), _status("failed", pending=1)]}

    out, calls = _run_grok_capture(tmp_path, plan, "pre-compact", capsys)

    assert "saved" not in out.out.lower()
    assert "capture failed" in out.err
    assert "grok-subdir-session" in out.err
    # Actionable: the exact foreground command that surfaces the real error.
    # The command starts with the resolved CLI (a full path in the fake-CLI
    # seam), rendered the way the hook renders it for this platform.
    cli = tmp_path / ("nmem.cmd" if os.name == "nt" else "nmem")
    token = _cli_token(cli)
    err = out.err.lower() if os.name == "nt" else out.err  # Windows paths are case-insensitive
    expect = lambda text: (text.lower() if os.name == "nt" else text)  # noqa: E731
    assert expect(f"{token} --json t save --from grok --session-id grok-subdir-session") in err
    assert expect(f"{token} --json t capture-status --queue-key queue-1") in err
    assert ["--json", "t", "capture-status", "--queue-key", "queue-1"] in calls
    record = _last_capture(tmp_path)
    assert record["status"] == "failed"
    assert record["session_id"] == "grok-subdir-session"
    assert record["runtime"] == "grok"


def test_pre_compact_reports_saved_only_after_thread_acknowledgment(tmp_path, capsys):
    receipt = {"thread_id": "grok-grok-subdir-session", "action": "created", "total_messages": 2}
    plan = {
        "statuses": [
            _status("pending", pending=1),
            _status("uploading", pending=1),
            _status("acknowledged", acknowledgments=[receipt]),
        ]
    }

    out, _calls = _run_grok_capture(tmp_path, plan, "pre-compact", capsys)

    assert "Nowledge Mem saved the current Grok Build thread before compaction." in out.out
    record = _last_capture(tmp_path)
    assert record["status"] == "saved"
    assert record["thread_ids"] == ["grok-grok-subdir-session"]


def test_background_capture_logs_failure_after_enqueue(tmp_path, capsys):
    plan = {"statuses": [_status("failed", pending=1)]}

    out, _calls = _run_grok_capture(tmp_path, plan, "session-end", capsys)

    assert out.out == ""
    assert "session-end capture failed" in out.err
    assert _last_capture(tmp_path)["status"] == "failed"


def test_capture_is_unconfirmed_when_cli_cannot_report_status(tmp_path, capsys):
    plan = {"status_exit": 2}

    out, _calls = _run_grok_capture(tmp_path, plan, "pre-compact", capsys)

    assert "saved" not in out.out.lower()
    assert "not confirmed" in out.err
    assert _last_capture(tmp_path)["status"] == "unconfirmed"


def test_capture_is_unconfirmed_when_status_never_settles(tmp_path, capsys):
    plan = {"statuses": [_status("pending", pending=1)]}

    with patch.object(nmem_hook_save, "FOREGROUND_CONFIRM_SECONDS", 0.2, create=True):
        out, _calls = _run_grok_capture(tmp_path, plan, "pre-compact", capsys)

    assert "saved" not in out.out.lower()
    assert "not confirmed" in out.err
    assert _last_capture(tmp_path)["status"] == "unconfirmed"


def test_disabled_automatic_capture_is_reported_as_disabled(tmp_path, capsys):
    plan = {
        "enqueue": {"status": "skipped", "reason": "automatic_capture_disabled"},
        "statuses": [],
    }

    with patch.object(nmem_hook_save, "SAVE_RETRY_DELAYS_SECONDS", (0.0,)):
        out, calls = _run_grok_capture(tmp_path, plan, "stop", capsys)

    assert "disabled" in out.err
    assert "no flushed transcript" not in out.err
    assert len(calls) == 1
    assert _last_capture(tmp_path)["status"] == "disabled"


def _cli_token(path):
    """How a recovery command must spell the configured executable."""
    if os.name == "nt":
        return subprocess.list2cmdline([str(path)])
    return shlex.quote(str(path))


def _decoy_path_nmem(tmp_path):
    """A different `nmem` that wins PATH lookup; it must never be suggested."""
    decoy_dir = tmp_path / "decoy-bin"
    decoy_dir.mkdir()
    decoy = decoy_dir / ("nmem.cmd" if os.name == "nt" else "nmem")
    decoy.write_text("@echo off\r\n" if os.name == "nt" else "#!/bin/sh\nexit 1\n")
    decoy.chmod(0o755)
    return decoy_dir, decoy


@pytest.mark.parametrize("path_mode", ["absent", "conflicting"])
@pytest.mark.parametrize("status", ["failed", "pending"])
def test_recovery_commands_keep_the_configured_cli(tmp_path, capsys, path_mode, status):
    cli_dir = tmp_path / "custom bin"
    plan = {"statuses": [_status(status, pending=1)]}
    if path_mode == "conflicting":
        decoy_dir, decoy = _decoy_path_nmem(tmp_path)
        extra_env = {"PATH": str(decoy_dir)}
    else:
        decoy = None
        empty = tmp_path / "empty-bin"
        empty.mkdir()
        extra_env = {"PATH": str(empty)}
    if os.name == "nt":
        extra_env = {}  # cmd.exe needs the system PATH; the decoy check below still applies

    with patch.object(nmem_hook_save, "FOREGROUND_CONFIRM_SECONDS", 0.2, create=True):
        out, _calls = _run_grok_capture(
            tmp_path, plan, "pre-compact", capsys, cli_dir=cli_dir, extra_env=extra_env
        )

    cli = cli_dir / ("nmem.cmd" if os.name == "nt" else "nmem")
    token = _cli_token(cli)
    assert " " in str(cli)
    if status == "failed":
        assert f"{token} --json t save --from grok --session-id grok-subdir-session" in out.err
    assert f"{token} --json t capture-status --queue-key queue-1" in out.err
    assert ": nmem --json" not in out.err
    assert "; queue: nmem --json" not in out.err
    if decoy is not None:
        assert str(decoy) not in out.err


def test_recovery_command_uses_windows_quoting_for_the_configured_cli():
    payload = {"sessionId": "s1", "cwd": "C:\\work"}
    cli = "C:\\Program Files\\nmem\\nmem.exe"
    with patch.object(nmem_hook_save.sys, "platform", "win32"):
        command = nmem_hook_save._diagnostic_save_command(payload, "s1", cli)
        hint = nmem_hook_save._capture_status_command(cli, "queue 1")

    assert command.startswith(f'"{cli}" --json t save --from ')
    assert hint == f'"{cli}" --json t capture-status --queue-key "queue 1"'


@pytest.mark.parametrize("status", ["stalled", "failed"])
def test_unacknowledged_terminal_status_does_not_claim_absence_or_success(
    tmp_path, capsys, status
):
    # The Thread may have been saved and only the queue acknowledgement lost,
    # so a stalled/failed queue proves neither that a Thread exists nor that
    # none does.
    receipt = {"thread_id": "grok-grok-subdir-session", "action": "created", "total_messages": 2}
    plan = {"statuses": [_status("pending", pending=1), _status(status, pending=1)]}
    plan_after_save = {
        "statuses": [_status(status, pending=1, acknowledgments=[receipt])]
    }
    for scenario, tmp in (("queued", tmp_path / "a"), ("after-save", tmp_path / "b")):
        tmp.mkdir()
        out, _calls = _run_grok_capture(
            tmp, plan if scenario == "queued" else plan_after_save, "pre-compact", capsys
        )
        err = out.err.lower()
        assert "saved" not in out.out.lower()
        assert f"capture status: {status}" in err
        assert "no thread was saved" not in err
        assert "nothing was saved" not in err
        assert "not saved" not in err
        assert "not known whether a thread was saved" in err
        assert "t list" in err
        assert "t capture-status --queue-key queue-1" in err
        assert _last_capture(tmp)["status"] == "failed"


# #13281: only events that end or compact a conversation report a boundary,
# and only to the capture subprocess. A per-turn event never reports one, even
# when the host process environment already carries a stale value.
@pytest.mark.parametrize(
    ("event", "expected"),
    [
        ("stop", None),
        ("hook", None),
        ("subagent-stop", None),
        ("pre-compact", "pre_compact"),
        ("session-end", "session_end"),
    ],
)
def test_capture_boundary_reaches_only_conversation_end_captures(
    tmp_path, capsys, event, expected
):
    plan = {"statuses": [_status("acknowledged")]}
    boundary_log = tmp_path / "boundary.jsonl"
    _repo, session_cwd, grok_env = _grok_git_subdirectory_session(tmp_path)
    env, _log = _fake_nmem(tmp_path, plan)
    payload = {"sessionId": "grok-subdir-session", "cwd": str(session_cwd)}
    argv = ["nmem-hook-save.py", "--event", event]
    with patch.dict(
        os.environ,
        {
            **grok_env,
            **env,
            "FAKE_NMEM_BOUNDARY_LOG": str(boundary_log),
            # A stale inherited value must never reach a per-turn capture.
            "NMEM_CAPTURE_BOUNDARY": "explicit_save",
        },
    ), patch.object(nmem_hook_save, "CAPTURE_STATUS_POLL_SECONDS", 0.0), \
        patch.object(nmem_hook_save.sys, "argv", argv), \
        patch.object(nmem_hook_save.sys, "stdin") as stdin:
        stdin.read.return_value = json.dumps(payload)
        assert nmem_hook_save.main() == 0
    capsys.readouterr()

    observed = [
        json.loads(line) for line in boundary_log.read_text(encoding="utf-8").splitlines()
    ]
    captures = [boundary for args, boundary in observed if args == ["--json", "t", "capture"]]
    assert captures == [expected]
    # Status polls and other CLI calls never carry the boundary.
    assert all(
        boundary is None or args == ["--json", "t", "capture"]
        for args, boundary in observed
    )


def test_background_worker_keeps_an_older_session_end_boundary(tmp_path):
    state_root = tmp_path / "hook-state"
    ended = nmem_hook_save._with_capture_boundary(
        {"session_id": "session-1", "transcript_path": "/tmp/one.jsonl"}, "session-end"
    )
    later_stop = nmem_hook_save._with_capture_boundary(
        {"session_id": "session-1", "transcript_path": "/tmp/one.jsonl", "turn": "late"},
        "stop",
    )
    key = nmem_hook_save._background_session_key(ended)

    with patch.object(nmem_hook_save, "_background_state_root", return_value=state_root), \
        patch.object(nmem_hook_save.subprocess, "Popen"), \
        patch.object(nmem_hook_save, "_capture_payload", return_value=0) as capture:
        nmem_hook_save._dispatch_background_capture(ended, "session-end")
        nmem_hook_save._enqueue_background_payload(key, later_stop)
        lease_token = nmem_hook_save._background_lease_path(key).read_text().split()[0]
        assert nmem_hook_save._drain_background_capture(key, "session-end", lease_token) == 0

    capture.assert_called_once()
    drained = capture.call_args.args[1]
    assert drained["turn"] == "late"
    assert drained[nmem_hook_save.PAYLOAD_BOUNDARY_KEY] == "session_end"


def test_claude_code_hooks_report_boundaries_only_on_conversation_end():
    hooks = json.loads(
        (Path(__file__).parent.parent / "hooks" / "hooks.json").read_text(encoding="utf-8")
    )["hooks"]
    # Claude Code side chats run as their own sessions; SubagentStop only
    # re-captured the parent session (see the test below).
    assert "SubagentStop" not in hooks

    def save_events(event):
        commands = [
            hook["command"]
            for group in hooks.get(event, [])
            for hook in group["hooks"]
            if "nmem-hook-save.py" in hook["command"]
        ]
        return [command.split("--event ", 1)[1].split()[0] for command in commands]

    assert save_events("PreCompact") == ["pre-compact"]
    assert save_events("SessionEnd") == ["session-end"]
    assert save_events("Stop") == ["stop"]
    for event in hooks:
        if event not in ("PreCompact", "SessionEnd"):
            for label in save_events(event):
                assert label not in nmem_hook_save.CAPTURE_BOUNDARY_BY_EVENT


def test_subagent_stop_payload_only_recaptures_the_parent_session(tmp_path):
    """#11890 evidence: dropping SubagentStop loses no side chat capture.

    Claude Code's SubagentStop input names the parent session and transcript;
    the subagent's own transcript arrives as agent_transcript_path, which the
    capture command never reads. The command is the same one the parent's next
    Stop builds. A side chat (fork) is its own session and is captured by its
    own Stop and SessionEnd hooks, where the CLI decides parent-Thread placement.
    """
    parent = {
        "session_id": "parent-session",
        "transcript_path": str(tmp_path / "parent.jsonl"),
        "cwd": str(tmp_path),
    }
    subagent_stop = {
        **parent,
        "hook_event_name": "SubagentStop",
        "agent_id": "agent-1",
        "agent_transcript_path": str(tmp_path / "subagents" / "agent-1.jsonl"),
    }
    side_chat_stop = {
        "session_id": "side-chat-session",
        "transcript_path": str(tmp_path / "side-chat.jsonl"),
        "cwd": str(tmp_path),
        "hook_event_name": "Stop",
    }
    with patch.dict(os.environ, {}, clear=False):
        for name in ("CLAUDE_PROJECT_DIR", "GROK_SESSION_ID", "GROK_HOOK_EVENT",
                     "GROK_WORKSPACE_ROOT", "GROK_PLUGIN_ROOT", "GROK_PLUGIN_DATA",
                     "CLAUDE_PLUGIN_ROOT", "NMEM_SPACE"):
            os.environ.pop(name, None)
        subagent_command = nmem_hook_save._build_command("/usr/local/bin/nmem", subagent_stop)
        parent_command = nmem_hook_save._build_command("/usr/local/bin/nmem", parent)
        side_chat_command = nmem_hook_save._build_command("/usr/local/bin/nmem", side_chat_stop)

    assert subagent_command == parent_command
    assert "agent-1" not in " ".join(subagent_command)
    assert side_chat_command[side_chat_command.index("--session-id") + 1] == "side-chat-session"
    assert side_chat_command[side_chat_command.index("--transcript-path") + 1] == str(
        tmp_path / "side-chat.jsonl"
    )


def test_windows_grok_handoff_uses_generated_desktop_shim_target(tmp_path, monkeypatch):
    local_data = tmp_path / "Local"
    wrapper = local_data / "Nowledge Mem CLI" / "bin" / "nmem.cmd"
    wrapper.parent.mkdir(parents=True)
    binary = tmp_path / "Nowledge Mem" / "_up_" / "rust-backend" / "nmem.exe"
    binary.parent.mkdir(parents=True)
    binary.touch()
    (binary.parent / "nmem-server.exe").touch()
    wrapper.write_text(
        f'@echo off\nREM nmem - Nowledge Mem CLI (Rust backend)\n"{binary}" %*\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("LOCALAPPDATA", str(local_data))
    assert nmem_hook_save._windows_desktop_nmem() == binary
    wrapper.write_text(wrapper.read_text() + "echo replaced\n")
    assert nmem_hook_save._windows_desktop_nmem() is None
    wrapper.write_text(f'@echo off\nREM nmem - Nowledge Mem CLI (Rust backend)\n"{binary}" %*\n')
    binary.unlink()
    assert nmem_hook_save._windows_desktop_nmem() is None


@pytest.mark.parametrize("event,expected", [("stop", "stop"), ("session-end", "session_end")])
def test_windows_grok_default_handoff_records_pending_native_receipt(tmp_path, event, expected):
    binary = tmp_path / "nmem.exe"
    observation = {"input": {"sessionId": "test-session", "cwd": str(tmp_path)}}
    with patch.object(nmem_hook_save.subprocess, "Popen") as run:
        child = run.return_value
        child.communicate.return_value = ('{"status":"enqueued","queue_key":"desktop-fixture"}', None)
        child.returncode = 0
        with patch.dict(os.environ, {"GROK_SESSION_ID": "ignored-fallback"}, clear=True), \
             patch.object(nmem_hook_save.sys, "platform", "win32"), \
             patch.object(nmem_hook_save, "_windows_desktop_nmem", return_value=binary), \
             patch.object(nmem_hook_save, "_record_capture_outcome") as receipt, \
             patch.object(nmem_hook_save, "_dispatch_background_capture") as dispatch:
            assert nmem_hook_save._try_grok_desktop_capture(observation, event) is True
        dispatch.assert_not_called()
    command = run.call_args.args[0]
    assert command == [str(binary), "--json", "hook", "capture", "--defer-to-desktop"]
    payload = json.loads(child.communicate.call_args.args[0])
    assert payload == {
        "version": 1, "event": expected, "source_app": "grok",
        "session_id": "test-session", "project": str(tmp_path.resolve()),
    }
    receipt.assert_called_once_with(
        event, "test-session", "unconfirmed", queue_key="desktop-fixture",
        detail="Desktop accepted the pending capture",
    )


def test_grok_runtime_recognized_from_grok_plugin_data(tmp_path):
    with patch.dict(os.environ, {"GROK_PLUGIN_DATA": str(tmp_path)}, clear=True):
        assert nmem_hook_save._host_runtime() == "grok"


@pytest.mark.parametrize("override", [
    "NMEM_CLI_PATH", "NMEM_API_URL", "NMEM_API_KEY", "NMEM_CLI_CONFIG_DIR",
    "NMEM_SESSION_CAPTURE_QUEUE_DIR", "NMEM_SPACE", "NMEM_SPACE_ID",
])
def test_windows_grok_handoff_preserves_explicit_legacy_routing(override):
    with patch.dict(os.environ, {"GROK_SESSION_ID": "grok", override: ""}, clear=True), \
         patch.object(nmem_hook_save.sys, "platform", "win32"), \
         patch.object(nmem_hook_save, "_windows_desktop_nmem") as resolve:
        assert nmem_hook_save._try_grok_desktop_capture({}, "stop") is False
    resolve.assert_not_called()


def test_windows_grok_handoff_rejects_unresolvable_transcript_home(tmp_path):
    with patch.dict(os.environ, {"GROK_SESSION_ID": "grok"}, clear=True), \
         patch.object(nmem_hook_save.sys, "platform", "win32"), \
         patch.object(nmem_hook_save, "_windows_desktop_nmem", return_value=tmp_path / "nmem.exe"), \
         patch.object(nmem_hook_save.Path, "expanduser", side_effect=RuntimeError("unknown home")), \
         patch.object(nmem_hook_save.subprocess, "Popen") as run:
        assert nmem_hook_save._try_grok_desktop_capture({"transcriptPath": "~missing/test.jsonl"}, "stop") is False
    run.assert_not_called()


def test_windows_grok_handoff_excludes_other_lifecycle_boundaries():
    with patch.dict(os.environ, {"GROK_SESSION_ID": "grok"}, clear=True), \
         patch.object(nmem_hook_save.sys, "platform", "win32"), \
         patch.object(nmem_hook_save, "_windows_desktop_nmem") as resolve:
        assert nmem_hook_save._try_grok_desktop_capture({}, "subagent-stop") is False
        assert nmem_hook_save._try_grok_desktop_capture({}, "pre-compact") is False
    resolve.assert_not_called()


@pytest.mark.parametrize("returncode,payload,fall_back,receipt_status", [
    (0, {"status": "skipped", "reason": "desktop_capture_consumer_unavailable"}, True, None),
    (2, {"status": "rejected", "reason": "error: unexpected argument '--defer-to-desktop' found"}, True, None),
    (2, {"error": "bad_arguments", "invalid_arg": "hook", "message": "error: unrecognized subcommand 'hook'"}, True, None),
    (2, {"error": "bad_arguments", "invalid_arg": "--defer-to-desktop", "message": "error: unexpected argument '--defer-to-desktop' found"}, True, None),
    (0, {"status": "skipped", "reason": "automatic_capture_disabled"}, False, "disabled"),
    (1, {"status": "rejected", "reason": "unexpected runtime failure"}, False, "unconfirmed"),
    (0, None, False, "unconfirmed"),
])
def test_windows_grok_handoff_falls_back_only_before_possible_enqueue(
    tmp_path, returncode, payload, fall_back, receipt_status
):
    with patch.dict(os.environ, {"GROK_SESSION_ID": "grok"}, clear=True), \
         patch.object(nmem_hook_save.sys, "platform", "win32"), \
         patch.object(nmem_hook_save, "_windows_desktop_nmem", return_value=tmp_path / "nmem.exe"), \
         patch.object(nmem_hook_save.subprocess, "Popen") as run, \
         patch.object(nmem_hook_save, "_record_capture_outcome") as record:
        run.return_value.returncode = returncode
        run.return_value.communicate.return_value = (json.dumps(payload), None)
        assert nmem_hook_save._try_grok_desktop_capture({}, "stop") is not fall_back
    if receipt_status is None:
        record.assert_not_called()
    else:
        assert record.call_args.args[2] == receipt_status


@pytest.mark.parametrize("error", [subprocess.TimeoutExpired("nmem", 1), OSError("post-launch pipe")])
def test_windows_grok_handoff_does_not_duplicate_an_unconfirmed_launch(tmp_path, error):
    with patch.dict(os.environ, {"GROK_SESSION_ID": "grok"}, clear=True), \
         patch.object(nmem_hook_save.sys, "platform", "win32"), \
         patch.object(nmem_hook_save, "_windows_desktop_nmem", return_value=tmp_path / "nmem.exe"), \
         patch.object(nmem_hook_save.subprocess, "Popen") as run, \
         patch.object(nmem_hook_save, "_record_capture_outcome") as record:
        run.return_value.communicate.side_effect = error
        assert nmem_hook_save._try_grok_desktop_capture({}, "session-end") is True
        run.return_value.kill.assert_called_once()
    assert record.call_args.args[2] == "unconfirmed"


def test_windows_grok_native_ack_without_grading_or_a_second_capture(tmp_path):
    binary = tmp_path / "nmem.exe"
    original = {"sessionId": "test-session", "transcriptPath": "explicit.jsonl"}
    env = {"GROK_SESSION_ID": "grok", "GROK_PLUGIN_DATA": str(tmp_path)}
    with patch.dict(os.environ, env, clear=True), \
         patch.object(nmem_hook_save.sys, "platform", "win32"), \
         patch.object(nmem_hook_save, "_windows_desktop_nmem", return_value=binary), \
         patch.object(nmem_hook_save.subprocess, "Popen") as spawn, \
         patch.object(nmem_hook_save, "_record_capture_outcome") as record, \
         patch.object(nmem_hook_save, "_dispatch_background_capture") as dispatch, \
         patch.object(nmem_hook_save, "_build_command") as legacy, \
         patch.object(nmem_hook_save, "_wait_for_capture") as wait, \
         patch.object(nmem_hook_save, "_run_command") as report:
        spawn.return_value.returncode = 0
        spawn.return_value.communicate.return_value = (
            '{"status":"enqueued","queue_key":"desktop-fixture"}', None,
        )
        assert nmem_hook_save._try_grok_desktop_capture(original, "session-end") is True
        assert json.loads(spawn.return_value.communicate.call_args.args[0])["transcript_path"] == "explicit.jsonl"
        report.assert_not_called()
        receipt_only, event = dispatch.call_args.args
        assert nmem_hook_save._background_session_key(original) != nmem_hook_save._background_session_key(receipt_only)
        assert nmem_hook_save.DESKTOP_RECEIPT_KEY not in nmem_hook_save._with_capture_boundary(receipt_only, event)
        wait.return_value = ("acknowledged", {"acknowledgments": [{"thread_id": "grok-test"}]}, None)
        assert nmem_hook_save._capture_payload(event, receipt_only) == 0
        assert wait.call_args.args[0:2] == (str(binary), "desktop-fixture")
        assert record.call_args.args[2] == "saved"
        report.assert_not_called()
        legacy.assert_not_called()
        assert spawn.call_count == 1


def test_windows_grok_pending_ack_never_relaunches_capture_or_reports_skills(tmp_path):
    binary = tmp_path / "nmem.exe"
    receipt_only = {"sessionId": "test-session", nmem_hook_save.DESKTOP_RECEIPT_KEY: {
        "binary": str(binary), "queue_key": "desktop-fixture",
    }}
    with patch.object(nmem_hook_save, "_windows_desktop_nmem", return_value=binary), \
         patch.object(nmem_hook_save, "_wait_for_capture", return_value=("unconfirmed", None, "pending")), \
         patch.object(nmem_hook_save, "_record_capture_outcome"), \
         patch.object(nmem_hook_save, "_build_command") as legacy, \
         patch.object(nmem_hook_save, "_run_command") as report:
        assert nmem_hook_save._capture_payload("session-end", receipt_only) == 0
    legacy.assert_not_called()
    report.assert_not_called()


@pytest.mark.parametrize("event", ["stop", "session-end"])
@pytest.mark.parametrize(
    "case",
    ["disabled", "delayed", "existing", "grok", "unknown", "unreadable", "relative", "symlink"],
)
def test_explicit_ephemeral_session_only_skips_new_missing_file_capture(tmp_path, event, case, capsys):
    transcript = tmp_path / "session.jsonl"
    if case == "existing":
        transcript.write_text("{}\n")
    elif case == "relative":
        transcript = Path("session.jsonl")
    elif case == "symlink":
        try:
            transcript.symlink_to(tmp_path / "missing")
        except OSError:
            pytest.skip("symlinks unavailable")
    env = {"CLAUDE_CODE_STARTER_SAVES_NOTHING": "1"}
    if case == "delayed":
        env.clear()
    elif case == "unknown":
        env["CLAUDE_CODE_STARTER_SAVES_NOTHING"] = "0"
    elif case == "grok":
        env["GROK_SESSION_ID"] = "other-host"
    payload = {"session_id": "session", "transcript_path": str(transcript)}
    with patch.dict(os.environ, env, clear=True), \
         patch.object(sys, "argv", ["hook", "--event", event, "--detach"]), \
         patch.object(nmem_hook_save, "_read_hook_input", return_value=payload), \
         patch.object(nmem_hook_save, "_try_grok_desktop_capture", return_value=False), \
         patch.object(nmem_hook_save, "_dispatch_background_capture") as dispatch:
        if case == "unreadable":
            with patch.object(Path, "lstat", side_effect=PermissionError):
                assert nmem_hook_save.main() == 0
        else:
            assert nmem_hook_save.main() == 0
        output = capsys.readouterr()
        assert output.out == ""
        if case == "disabled":
            dispatch.assert_not_called()
            assert output.err == (
                "nowledge-mem: capture skipped because Claude Code session persistence is disabled.\n"
            )
        else:
            assert output.err == ""
            dispatch.assert_called_once_with(ANY, event)


def test_ephemeral_flag_preserves_already_queued_work():
    with patch.dict(os.environ, {"CLAUDE_CODE_STARTER_SAVES_NOTHING": "1"}, clear=True), \
         patch.object(sys, "argv", [
             "hook", "--event", "stop", "--background-worker", "job", "--lease-token", "lease",
         ]), \
         patch.object(nmem_hook_save, "_drain_background_capture", return_value=0) as drain:
        assert nmem_hook_save.main() == 0
    drain.assert_called_once_with("job", "stop", "lease")


def test_session_start_detach_spawns_capture_catch_up_without_capturing():
    argv = ["nmem-hook-save.py", "--event", "session-start", "--detach"]

    with patch.object(nmem_hook_save.sys, "argv", argv), \
        patch.object(nmem_hook_save.sys, "stdin") as stdin, \
        patch.object(nmem_hook_save, "_spawn_capture_catch_up") as catch_up, \
        patch.object(nmem_hook_save, "_dispatch_background_capture") as dispatch, \
        patch.object(nmem_hook_save, "_capture_payload") as capture:
        stdin.read.return_value = json.dumps({"session_id": "s", "source": "startup"})
        assert nmem_hook_save.main() == 0

    catch_up.assert_called_once_with()
    dispatch.assert_not_called()
    capture.assert_not_called()


def test_capture_catch_up_runs_capture_retry_detached(tmp_path):
    with patch.object(nmem_hook_save, "_nmem_command", return_value="/usr/bin/nmem"), \
        patch.object(nmem_hook_save, "_background_state_root", return_value=tmp_path), \
        patch.object(nmem_hook_save.sys, "platform", "darwin"), \
        patch.object(nmem_hook_save.subprocess, "Popen") as popen:
        assert nmem_hook_save._spawn_capture_catch_up() is True

    command = popen.call_args.args[0]
    kwargs = popen.call_args.kwargs
    assert Path(command[1]).name == "nmem_catch_up.py"
    assert command[2:] == ["/usr/bin/nmem", "--json", "t", "capture-retry", "--catch-up"]
    assert kwargs["start_new_session"] is True
    assert kwargs["stdin"] is subprocess.DEVNULL
    assert nmem_hook_save.CAPTURE_BOUNDARY_ENV not in kwargs["env"]
    assert kwargs["stdout"] == subprocess.DEVNULL
    assert not (tmp_path / "catch-up.log").exists()


def test_capture_catch_up_is_a_no_op_without_nmem(tmp_path):
    with patch.object(nmem_hook_save, "_nmem_command", return_value=None), \
        patch.object(nmem_hook_save, "_background_state_root", return_value=tmp_path), \
        patch.object(nmem_hook_save.subprocess, "Popen") as popen:
        assert nmem_hook_save._spawn_capture_catch_up() is False

    popen.assert_not_called()


def test_capture_catch_up_survives_spawn_failure(tmp_path, capsys):
    with patch.object(nmem_hook_save, "_nmem_command", return_value="/usr/bin/nmem"), \
        patch.object(nmem_hook_save, "_background_state_root", return_value=tmp_path), \
        patch.object(nmem_hook_save.subprocess, "Popen", side_effect=OSError("boom")):
        assert nmem_hook_save._spawn_capture_catch_up() is False

    assert "capture catch-up" in capsys.readouterr().err


def test_session_start_hook_runs_capture_catch_up_on_startup_and_resume():
    hooks = json.loads((SCRIPT_PATH.parent.parent / "hooks" / "hooks.json").read_text())
    groups = hooks["hooks"]["SessionStart"]
    catch_up = [
        (group["matcher"], hook)
        for group in groups
        for hook in group["hooks"]
        if "--event session-start" in hook["command"]
    ]

    assert len(catch_up) == 1
    matcher, hook = catch_up[0]
    assert matcher == "startup|resume"
    assert "nmem-hook-save.py" in hook["command"]
    assert "--detach" in hook["command"]
    assert hook["command"].rstrip().endswith("|| true")
    assert hook["timeout"] <= 5


def test_capture_catch_up_preserves_native_windows_command():
    cli = r"C:\Program Files\Mem\nmem.cmd"
    with patch.object(nmem_hook_save, "_nmem_command", return_value=cli), \
         patch.object(nmem_hook_save.sys, "platform", "win32"), \
         patch.object(nmem_hook_save.subprocess, "Popen") as spawn:
        expected = nmem_hook_save._build_nmem_command(cli, "--json", "t", "capture-retry", "--catch-up")
        assert nmem_hook_save._spawn_capture_catch_up()
        assert spawn.call_args.args[0][2:] == ["--windows-command", expected]
