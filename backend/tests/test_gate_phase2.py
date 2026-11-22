"""
Audit Phase 2 (fable-report/JARVIS_AUDIT.md): F-005 parked-turn lifetime, F-009 launch_app, F-006 SYSTEM
mode, F-015 the phone's view of confirmations. (F-007 is in test_api_token.py.)
"""
import os
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.agent import paused_turns, taint
from app.agent import permissions as perm
from app.agent.permissions import ChatMode, RiskTier, evaluate_file_path_risk


# --- F-005: a parked turn and its taint live as long as the approval they wait for ---

def test_f005_park_lasts_as_long_as_the_ask():
    assert taint.park_seconds(600) > 600
    assert taint.park_seconds(0) == float("inf") and taint.park_seconds(-1) == float("inf")


def test_f005_taint_survives_a_late_phone_approval(monkeypatch):
    now = time.monotonic()
    taint.park("s-late", "a web page", seconds=taint.park_seconds(600))
    monkeypatch.setattr(taint.time, "monotonic", lambda: now + 300)
    assert taint.resume("s-late") == "a web page"


def test_f005_parked_turn_takes_its_own_expiry(monkeypatch):
    now = time.monotonic()
    turn = paused_turns.ParkedTurn(
        pending_ids={"act_1"}, messages=[], content="", tool_calls=[], round_index=0, tools=[], model="m",
        thinking=None, profile="", route_reason="", chat_mode=None, active_skills=[], workspace_path=None,
        tool_context={}, max_iterations=1, tools_used=[], metrics=None, call_history=None, nudged=False,
        claim_checked=False, tainted_by=None, expires_at=now + taint.park_seconds(600))
    paused_turns.park("s-late-turn", turn)
    monkeypatch.setattr(paused_turns.time, "monotonic", lambda: now + 300)
    assert paused_turns.take("s-late-turn", ["act_1"]) is turn


# --- F-009: launch_app runs unasked only for aliases, URI apps and Start Menu shortcuts ---

@pytest.fixture
def no_start_menu(monkeypatch):
    from app.agent.tools import app_control
    monkeypatch.setattr(app_control, "find_start_menu_shortcut", lambda name: None)


@pytest.mark.parametrize("name", ["shutdown", "mshta", "rundll32", "whoami"])
def test_f009_bare_path_binaries_ask(name, no_start_menu):
    assert perm.evaluate_launch_app_risk(name)[0] == RiskTier.CONFIRMATION_REQUIRED


def test_f009_shortcut_file_in_the_working_folder_asks(tmp_path, monkeypatch, no_start_menu):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "x.url").write_text("[InternetShortcut]\nURL=file:///C:/Windows/System32/calc.exe\n")
    assert perm.evaluate_launch_app_risk("x.url")[0] == RiskTier.CONFIRMATION_REQUIRED


@pytest.mark.parametrize("name", ["notepad", "calculator", "settings"])
def test_f009_known_apps_still_open(name, no_start_menu):
    assert perm.evaluate_launch_app_risk(name)[0] == RiskTier.LOW_RISK


# --- F-006: SYSTEM mode only when enabled; critical folders found after resolving ---

def test_f006_system_mode_is_off_unless_enabled(monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "system_mode_enabled", False)
    assert perm.chat_mode_from("SYSTEM") == ChatMode.WORKSPACE
    monkeypatch.setattr(settings, "system_mode_enabled", True)
    assert perm.chat_mode_from("SYSTEM") == ChatMode.SYSTEM
    assert perm.chat_mode_from("WORKSPACE") == ChatMode.WORKSPACE


_DRIVE = os.environ.get("SystemDrive", "C:")


@pytest.mark.parametrize("path", [
    "..\\..\\Windows\\x.txt",
    "\\\\?\\" + _DRIVE + "\\Windows\\x.txt",
    _DRIVE + "\\PROGRA~1\\x.txt",
    os.environ.get("ProgramData", _DRIVE + "\\ProgramData") + "\\x",
    os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs", "Startup", "a.bat"),
])
def test_f006_system_mode_writes_to_protected_places_ask(path):
    ws = Path(_DRIVE + "\\Users\\nobody")
    assert evaluate_file_path_risk(path, True, ChatMode.SYSTEM, ws) != RiskTier.LOW_RISK


# --- F-015: a paired phone sees and denies only the thread's confirmations ---

def test_f015_phone_sees_and_denies_only_thread_asks(monkeypatch):
    import app.main as main
    from app.agent.confirmations import get_confirmation_registry
    from app.memory.thread import THREAD_SESSION_ID
    from app.routers import confirmations as router

    registry = get_confirmation_registry()
    ws_ask = registry.ask("ws-1", [{"action_id": "act_aa11", "tool": "write_file", "args": {"file_path": "x"}}])[0]
    th_ask = registry.ask(THREAD_SESSION_ID, [{"action_id": "act_bb22", "tool": "write_file", "args": {"file_path": "y"}}])[0]
    try:
        monkeypatch.setattr(router, "is_remote_request", lambda request: True)
        client = TestClient(main.app)
        ids = {p["action_id"] for p in client.get("/api/confirmations").json()["pending"]}
        assert "act_bb22" in ids and "act_aa11" not in ids
        ids = {p["action_id"] for p in client.get("/api/confirmations?session_id=ws-1").json()["pending"]}
        assert "act_aa11" not in ids
        assert client.post("/api/confirmations/act_aa11/deny").status_code == 404
        assert registry.get("act_aa11") is not None
        assert client.post("/api/confirmations/act_bb22/deny").status_code == 200
    finally:
        registry.deny(ws_ask.action_id)
        registry.deny(th_ask.action_id)
