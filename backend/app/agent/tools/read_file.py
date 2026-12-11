import os
import time
from pathlib import Path
from typing import Optional
from app.agent.tools.paths import freeform_root, resolve_tool_path
from app.agent.tools.file_kinds import CLUTTER_DIRS, binary_refusal, file_facts, is_binary
from app.agent.tools.doc_readers import kind_of, read_document

_MAX_TEXT_CHARS = 2 * 1024 * 1024
_SEARCH_SECONDS = 3
_SEARCH_ENTRIES = 20_000


def _find_by_name(root: Path, name: str) -> Optional[Path]:
    deadline = time.monotonic() + _SEARCH_SECONDS
    remaining = _SEARCH_ENTRIES
    name = os.path.normcase(name)
    folders = [root]
    while folders and time.monotonic() < deadline:
        try:
            with os.scandir(folders.pop()) as entries:
                for entry in entries:
                    if not remaining or time.monotonic() >= deadline:
                        return None
                    remaining -= 1
                    if os.path.normcase(entry.name) == name and entry.is_file():
                        candidate = Path(entry.path).resolve()
                        if root in candidate.parents:
                            return candidate
                    elif entry.name not in CLUTTER_DIRS and entry.is_dir(follow_symlinks=False):
                        folders.append(entry.path)
        except OSError:
            continue
    return None


def _read_text_range(stream, first: int, last: Optional[int]):
    deadline = time.monotonic() + _SEARCH_SECONDS
    parts = []
    remaining = _MAX_TEXT_CHARS
    line = 1
    partial = False
    large_file = os.fstat(stream.fileno()).st_size > _MAX_TEXT_CHARS
    while True:
        if time.monotonic() >= deadline:
            return "Error: Reading this line range took too long."
        part = stream.readline(64 * 1024)
        if not part:
            total = line if partial else line - 1
            break
        if line >= first and (last is None or line <= last):
            if len(part) > remaining:
                return "Error: This line range is too large. Request fewer or shorter lines."
            parts.append(part)
            remaining -= len(part)
        partial = not part.endswith("\n")
        if not partial:
            if large_file and line == last and line >= first:
                return None, "".join(parts)
            line += 1
    return total, "".join(parts)

def read_file(
    file_path: str,
    start_line: Optional[int] = None,
    end_line: Optional[int] = None,
    workspace_path: Optional[str] = None,
    allow_outside: bool = False,
) -> str:
    """
    Read and return the text contents of a LOCAL file on disk (in the workspace; a path outside it asks the user first).
    Also reads PDF, docx, xlsx, pptx, odt, ods, odp, epub, rtf.
    Do NOT use this tool for web URLs (http/https); use fetch_url instead.
    For a long file, read it in parts with start_line/end_line -- a very long result is cut down
    to its beginning and end, so the middle of a big file is only reachable by line range.

    Args:
        file_path: Relative path or name of the local file to read (e.g. 'docs/PLAN.md', 'script.py', 'test.txt').
        start_line: Optional first line to return (1-based). Omit both to read the whole file.
        end_line: Optional last line to return (inclusive).
        workspace_path: Optional active project workspace root boundary.
    """
    raw_path = str(file_path or "").strip()
    if not raw_path:
        return "Error: File path cannot be empty."

    if raw_path.startswith("http://") or raw_path.startswith("https://"):
        return f"Error: '{file_path}' is a web URL, not a local file on disk. Please invoke the 'fetch_url(url=\"{file_path}\")' tool to read this web page."

    resolved_path, ws_root, err = resolve_tool_path(raw_path, workspace_path, allow_outside)
    if err:
        return err
    path = resolved_path
    given = path

    # Fallback resolution inside workspace if not found directly
    if not path.exists():
        candidates = [
            ws_root / "files" / Path(raw_path).name,
            ws_root / ".jarvis" / "attachments" / Path(raw_path).name,
            ws_root / Path(raw_path).name,
        ]
        for cand in candidates:
            cand_res = cand.resolve()
            if (cand_res == ws_root or ws_root in cand_res.parents) and cand_res.exists() and cand_res.is_file():
                path = cand_res
                break

    if not path.exists() and ws_root != freeform_root():
        path = _find_by_name(ws_root, Path(raw_path).name) or path

    if not path.exists():
        return f"Error: File not found at '{file_path}' within workspace '{ws_root}'."
    if path.is_dir():
        return f"Error: '{file_path}' is a directory, not a file."
    from app.agent.captioner import IMAGE_MIMES
    if path.suffix.lower() in IMAGE_MIMES:
        # The orchestrator swaps the marker for the pixels (a model that can see) or a fresh
        # description answering the user's message (the captioner) -- see screen.py.
        return f"Image file '{file_path}' ({file_facts(path)}). [image:{path}]"
    document = kind_of(path) is not None  # PDF / Word / Excel / PowerPoint: text is extracted, not read raw
    if not document and is_binary(path):
        return binary_refusal(path, file_path)
    # Found by name somewhere else in the workspace: say so, or the model reports on the wrong file.
    note = ""
    if path != given:
        note = f"[Nothing at '{file_path}'; this is '{os.path.relpath(path, ws_root).replace(os.sep, '/')}']\n"

    if document:
        content = read_document(path, file_path)
        if content.startswith("Error:"):
            return content
        if start_line is None and end_line is None:
            return note + content

    # A line range: say which lines these are, so the model can ask for the next part.
    try:
        first = max(1, int(start_line)) if start_line is not None else 1
        last = int(end_line) if end_line is not None else None
    except (TypeError, ValueError):
        return "Error: start_line and end_line must be whole numbers."

    if document:
        lines = content.splitlines(keepends=True)
        total = len(lines)
        selected = "".join(lines[first - 1:max(0, last) if last is not None else None])
    else:
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as stream:
                if start_line is None and end_line is None:
                    content = stream.read(_MAX_TEXT_CHARS + 1)
                    if len(content) > _MAX_TEXT_CHARS:
                        return "Error: This file is too large to read at once. Specify a line range."
                    return note + content
                result = _read_text_range(stream, first, last)
        except OSError as e:
            return f"Error reading file '{file_path}': {e}"
        if isinstance(result, str):
            return result
        total, selected = result

    if total is None:
        return note + f"[Lines {first}-{last} in '{file_path}']\n" + selected
    last = min(total, last) if last is not None else total
    if total == 0:
        return f"'{file_path}' is empty."
    if first > total:
        return f"Error: start_line {first} is past the end of '{file_path}' ({total} lines)."
    if last < first:
        return f"Error: end_line {last} is before start_line {first}."
    return note + f"[Lines {first}-{last} of {total} in '{file_path}']\n" + selected
