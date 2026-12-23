from pathlib import Path


def test_host_owns_bridge_turns():
    root = Path(__file__).resolve().parents[1]
    assert not (root / "scripts/bridge-wake.py").exists()
    skill = (root / "skills/bridge/SKILL.md").read_text(encoding="utf-8")
    assert "bridge.new_mail" in skill
    assert "The host owns scheduling" in skill
