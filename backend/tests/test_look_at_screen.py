"""look_at_screen (tool review batch 5, 2026-10-01): capture, downscale, hand the image to the
model on the tool result when it can see, say so when it can't; runs only when asked to look."""
from unittest.mock import patch

from PIL import Image

from app.agent.permissions import evaluate_tool_permission
from app.agent.tools import screen


def _fake_grab(*args, **kwargs):
    return Image.new("RGB", (2560, 1440), "white")


def test_capture_is_downscaled_and_saved(tmp_path, monkeypatch):
    monkeypatch.setattr(screen, "SCREENSHOT_DIR", tmp_path)
    with patch("PIL.ImageGrab.grab", _fake_grab):
        out = screen.look_at_screen()
    assert out.startswith("Screenshot of the main screen (1280x720)")
    path = screen.MARKER_RE.search(out).group(1)
    assert Image.open(path).size == (1280, 720)


def test_a_window_that_is_not_open_is_reported(monkeypatch):
    monkeypatch.setattr(screen, "_window_bbox", lambda q: (None, ""))
    assert screen.look_at_screen(window="photoshop") == "No open window matches 'photoshop'."
    monkeypatch.setattr(screen, "_window_bbox", lambda q: (None, "Notes - Notepad"))
    assert "minimized" in screen.look_at_screen(window="notepad")


def test_the_model_gets_pixels_only_when_it_can_see(tmp_path):
    shot = tmp_path / "s.png"
    Image.new("RGB", (10, 10)).save(shot)
    result = f"Screenshot of the main screen (10x10), taken 12:00:00. [screenshot:{shot}]"
    parts = screen.screenshot_tool_content(result, can_see=True)
    assert parts[0] == {"type": "text", "text": "Screenshot of the main screen (10x10), taken 12:00:00. [screenshot]"}
    assert parts[1]["image_url"]["url"].startswith("data:image/png;base64,")
    blind = screen.screenshot_tool_content(result, can_see=False)
    assert isinstance(blind, str) and "can't see images right now" in blind
    assert screen.screenshot_tool_content("Error: x", can_see=True) == "Error: x"


def test_it_runs_when_asked_to_look_and_asks_otherwise():
    for message in ("what's on my screen?", "look at this error", "can you see this window",
                    "take a screenshot"):
        assert evaluate_tool_permission("look_at_screen", {}, user_message=message).allowed, message
    unprompted = evaluate_tool_permission("look_at_screen", {}, user_message="open discord")
    assert not unprompted.allowed and "didn't ask" in unprompted.reason


# --- PLAN 4.30 (2026-11-09): a model that can't see gets the captioner's description instead ---

def test_a_blind_model_gets_the_caption_and_the_path_to_read_again(tmp_path):
    shot = tmp_path / "s.png"
    Image.new("RGB", (10, 10)).save(shot)
    result = f"Screenshot of the main screen (10x10), taken 12:00:00. [screenshot:{shot}]"

    out = screen.screenshot_tool_content(result, can_see=False, caption="A TypeError on line 42.")

    assert isinstance(out, str) and "A TypeError on line 42." in out
    assert f"[File on disk: {shot} -- read_file it to look again]" in out
    assert "[screenshot:" not in out


def test_read_file_on_an_image_returns_the_image_marker(tmp_path):
    from app.agent.tools.read_file import read_file

    img = tmp_path / "chart.png"
    Image.new("RGB", (10, 10)).save(img)

    out = read_file("chart.png", workspace_path=str(tmp_path))

    assert screen.image_marker(out) == img.resolve()
    assert "[image]" in screen.screenshot_tool_content(out, can_see=False, caption="A bar chart.")


import pytest  # noqa: E402


@pytest.mark.asyncio
@pytest.mark.parametrize("can_see", [False, True])
async def test_orchestrator_captions_a_read_image_for_a_blind_slot_with_the_users_question(tmp_path, monkeypatch, can_see):
    from app.agent import captioner as capmod
    from app.agent.orchestrator import AgentOrchestrator

    img = tmp_path / "chart.png"
    Image.new("RGB", (10, 10)).save(img)
    asked = []

    class FakeCaptioner:
        available = True

        async def describe(self, path, prompt):
            asked.append((path, prompt))
            return "Wednesday is highest, 15 hours."

    monkeypatch.setattr(capmod, "get_image_captioner", lambda: FakeCaptioner())
    orch = AgentOrchestrator.__new__(AgentOrchestrator)
    monkeypatch.setattr(AgentOrchestrator, "_slot_has_vision", lambda self, slot, provider: can_see)

    out = await orch._tool_message_content("read_file", f"Image file 'chart.png'. [image:{img}]", "main",
                                           "which day is highest?")

    if can_see:
        assert isinstance(out, list) and out[1]["type"] == "image_url" and asked == []
    else:
        assert "Wednesday is highest, 15 hours." in out
        assert '"which day is highest?"' in asked[0][1]
    assert await orch._tool_message_content("read_file", "plain text", "main", "q") == "plain text"
