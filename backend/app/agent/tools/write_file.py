import logging
import os
from typing import Optional

from app.agent.study import parse_deck, quote_card_answers
from app.agent.tools.doc_readers import kind_of
from app.agent.tools.doc_writers import (BUILDABLE_EXTENSIONS, BuildError, build_document, picture_count, pictures_named,
                                        workspace_image_loader, write_bytes_atomic)
from app.agent.tools.file_check import check_written
from app.agent.tools.file_kinds import is_binary
from app.agent.tools.file_safety import backup_file, shown
from app.agent.tools.paths import is_inside, resolve_tool_path

logger = logging.getLogger("jarvis.agent.tools.write_file")


def write_file(
    file_path: str,
    content: str,
    overwrite: bool = True,
    workspace_path: Optional[str] = None,
    project_id: Optional[str] = None,
    allow_outside: bool = False,
    append: bool = False,
    user_message: Optional[str] = None,
) -> str:
    """
    Create, replace or append to a file. Set `reason` for the approval card.
    A .docx/.xlsx/.pdf/.pptx path is built from Markdown (docx/pdf: ![](x.png) = picture; pptx: '---' = new slide; xlsx: CSV, '--- sheet: Name ---' = sheet).
    Makes missing folders.

    Args:
        file_path: Relative path of the file to create (e.g. 'scripts/run.py', 'docs/notes.md').
        content: The text/code content to write into the file.
        overwrite: Whether to overwrite the file if it already exists (default True).
        workspace_path: Optional active project workspace root boundary.
        project_id: Optional project identifier for RAG indexing.
    """
    clean_path_str = str(file_path or "").strip()
    if not clean_path_str:
        return "Error: File path cannot be empty."

    path, ws_root, err = resolve_tool_path(clean_path_str, workspace_path, allow_outside, what="Target path")
    if err:
        return err

    if path.exists() and path.is_dir():
        return f"Error: Cannot write to '{file_path}' because it is a directory."

    if append and (path.suffix.lower() not in (".md", ".txt") or not path.is_file() or is_binary(path)):
        return "Error: append requires an existing Markdown or text file."

    # A document format Jarvis can read but not build (.odt, .rtf, .epub, .xlsm, legacy .doc/.xls/.ppt): writing text
    # there would save plain text under a document name -- a corrupt file reported as a success.
    if kind_of(path) is not None and path.suffix.lower() not in BUILDABLE_EXTENSIONS:
        return (f"Error: Jarvis can't write {path.suffix.lower()} files (the text would be saved as plain text and the file "
                "would no longer open). Write a .docx, .xlsx, .pdf or .pptx instead, or a .md / .txt / .csv file.")

    if path.exists() and not overwrite and not append:
        return f"Error: File '{file_path}' already exists and overwrite is set to False."

    if (path.parent.name.lower() == "flashcards" and path.suffix.lower() == ".csv"
            and content.lstrip("\ufeff").startswith("question,answer,box,due")
            and parse_deck(content) is None):
        content = quote_card_answers(content)
        if parse_deck(content) is None:
            return ("Error: invalid flashcard CSV. Separate question and answer with a comma, quote fields "
                    "containing commas, then include box (1-5) and due (YYYY-MM-DD). No file changed.")

    # Word / Excel / PDF: built from the text first, so a failed build leaves any existing file untouched.
    document = None
    if path.suffix.lower() in BUILDABLE_EXTENSIONS:
        try:
            document = build_document(path.suffix, content, image_loader=workspace_image_loader(path, ws_root))
            if path.suffix.lower() == ".pptx" and user_message:
                from app.agent.action_checks import requested_slides
                from io import BytesIO
                from zipfile import ZipFile
                count = requested_slides(user_message)
                if count is not None:
                    with ZipFile(BytesIO(document[0])) as deck:
                        actual = sum(p.startswith("ppt/slides/slide") and p.endswith(".xml") for p in deck.namelist())
                    if actual != count:
                        return f"Error: generated {actual} slides, expected {count}. No file changed."
        except BuildError as e:
            return f"Error: could not build '{file_path}': {e}."
        except Exception as e:
            logger.error("Failed to build '%s': %s", file_path, e)
            return f"Error: could not build '{file_path}': {type(e).__name__}: {e}."

    # A Word file or PDF with pictures, read and rewritten: read_file never showed the pictures, so the new text can't
    # place them. The write goes ahead (the old version is backed up) but the result says how many were dropped.
    lost_pictures = 0
    if document is not None and path.exists() and path.suffix.lower() in (".docx", ".pdf"):
        before = picture_count(path)
        if before:
            lost_pictures = max(0, before - pictures_named(content))

    try:
        backup = backup_file(path, ws_root) if path.exists() else None
        path.parent.mkdir(parents=True, exist_ok=True)

        if document is not None:
            data, summary, note = document
            write_bytes_atomic(path, data)
            if path.read_bytes() != data:
                return f"Error: '{file_path}' was written but its contents could not be verified."
            logger.info("Successfully wrote %s (%d bytes) to '%s'", summary, len(data), path)
            result = f"Successfully wrote {summary} to '{file_path}'."
            if note:
                result += f" {note}"
            if lost_pictures:
                result += (f" Warning: the file it replaced had {lost_pictures} more picture{'s' if lost_pictures != 1 else ''} "
                           "than this text places (read_file doesn't show pictures), so "
                           f"{'they are' if lost_pictures != 1 else 'it is'} not in the new version. Tell the user.")
            if backup:
                result += f" The previous version is saved as '{shown(backup, ws_root)}'."
            return result

        content_str = str(content or "")
        if append:
            # The file was already backed up above. Append only the new text so a review does
            # not have to regenerate the preceding batches or risk replacing them.
            # Open without O_CREAT so a deleted report cannot turn into a partial new file.
            with open(path, "a", encoding="utf-8",
                      opener=lambda name, flags: os.open(name, flags & ~os.O_CREAT)) as stream:
                if content_str:
                    stream.write("\n" + content_str)
        else:
            path.write_text(content_str, encoding="utf-8")

        line_count = len(content_str.splitlines()) if content_str else 0
        char_count = len(content_str)
        logger.info("Successfully wrote %d chars (%d lines) to '%s'", char_count, line_count, path)

        if is_inside(path, ws_root):
            from app.agent.tools.workspace_index import reindex
            reindex(path, project_id)

        verb = "appended" if append else "wrote"
        result = f"Successfully {verb} {char_count} characters ({line_count} lines) to '{file_path}'."
        if backup:
            result += f" The previous version is saved as '{shown(backup, ws_root)}'."
        checked = check_written(path, None if append else content_str)
        return f"{result} {checked}" if checked else result
    except PermissionError as e:
        logger.error("Failed to write file '%s': %s", file_path, e)
        if document is not None:
            return (f"Error: '{file_path}' is open in another program (Word, Excel or PowerPoint?) or read-only, so it can't be replaced. "
                    "Ask the user to close it, then try again.")
        return f"Error writing file '{file_path}': {str(e)}"
    except Exception as e:
        logger.error("Failed to write file '%s': %s", file_path, e)
        return f"Error writing file '{file_path}': {str(e)}"
