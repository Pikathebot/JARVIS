import pytest

from app.agent.tools.registry import execute_tool
from app.secret_scrubbing import REDACTED, scrub_text


@pytest.mark.parametrize("text", [
    "api_key = sk-proj-" + "B" * 32,
    "password: hunter22",
    'password = "anything at all"',
    "Authorization: Bearer abcdef123456",
    "token=Zx81kQpLm2",
    "https://user:pa55word@example.com/x",
    "the verification code is 482913",
])
def test_secrets_are_masked(text):
    assert REDACTED in scrub_text(text)


@pytest.mark.parametrize("text", [
    "token = settings.api_token",
    "password = os.environ['DB_PASS']",
    "if not secret: return",
    "max token: 4096",
    "token = get_token()",
    "token = api_token",
])
def test_code_and_plain_values_are_left_alone(text):
    assert scrub_text(text) == text


@pytest.mark.parametrize("tool, args", [
    ("write_file", {"file_path": "x.py", "content": f"token = {REDACTED}\n"}),
    ("patch_file", {"file_path": "x.py", "search_block": "a", "replacement_block": f"key: {REDACTED}"}),
])
def test_a_masked_value_is_never_written_back(tool, args, tmp_path):
    result = execute_tool(tool, args, context={"workspace_path": str(tmp_path)})
    assert result.startswith("Error") and REDACTED in result
    assert not (tmp_path / "x.py").exists()
