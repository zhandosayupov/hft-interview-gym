import json
import shutil
import sys

import pytest

from gym import doctor, tools
from gym.__main__ import DESKTOP_PREFIX, desktop_instructions

from .conftest import REPO


def _config(users, kind, content):
    sub = {"exe": "AppData/Roaming/Claude",
           "store": "AppData/Local/Packages/AnthropicPBC.Claude_abc/LocalCache/Roaming/Claude"}[kind]
    p = users / "me" / sub / "claude_desktop_config.json"
    p.parent.mkdir(parents=True)
    p.write_text(content, encoding="utf-8")


@pytest.mark.parametrize("kind", ["exe", "store"])
def test_desktop_config_found(ws, tmp_path, kind, capsys):
    users = tmp_path / "Users"
    args = ["-d", "Ubuntu", "--exec", f"{ws.root}/.venv/bin/python", "-m", "gym.server"]
    # Windows editors like to add a BOM.
    _config(users, kind, "\ufeff" + json.dumps(
        {"mcpServers": {"hft-gym": {"args": args}, "other": {"env": {"KEY": "SECRET"}}}}))
    c = doctor.Checks()
    doctor.check_desktop(c, ws, users)
    out = capsys.readouterr().out
    assert c.failed == 0 and "[ok]" in out and "SECRET" not in out


@pytest.mark.parametrize("content,expected", [
    ("{", "unreadable"), ("{}", "no hft-gym entry"),
    ('{"mcpServers": {"hft-gym": {"args": ["/old/.venv/bin/python"]}}}', "another folder"),
])
def test_desktop_config_problems(ws, tmp_path, capsys, content, expected):
    _config(tmp_path / "Users", "exe", content)
    c = doctor.Checks()
    doctor.check_desktop(c, ws, tmp_path / "Users")
    assert c.failed == 1 and expected in capsys.readouterr().out


@pytest.mark.skipif(not shutil.which("bash"), reason="bash required")
def test_server_check_uses_the_real_wrapper(capsys):
    c = doctor.Checks()
    doctor.check_server(c, "wrapper", "bash", [str(REPO / "scripts/run-server.sh")], REPO)
    assert c.failed == 0, capsys.readouterr().out


def test_server_check_reports_a_broken_command(capsys):
    c = doctor.Checks()
    doctor.check_server(c, "missing", "/no/such/binary", [], REPO)
    doctor.check_server(c, "dies", sys.executable, ["-c", "raise SystemExit(1)"], REPO)
    assert c.failed == 2


def test_instructions_name_every_tool():
    text = desktop_instructions()
    assert all(DESKTOP_PREFIX + f.__name__ in text for f in tools.ALL_TOOLS)
