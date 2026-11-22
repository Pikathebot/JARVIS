---
name: long_review
description: Proofread or review a long document (book, PDF, essay, chapters) in batches, saving findings to a report file as it goes.
triggers:
  - proofread
  - proof read
  - proofreading
  - grammar
  - grammatical
  - punctuation
  - spelling mistakes
  - line edit
  - copy edit
  - critique this
  - book review
  - pdf review
  - review the book
  - review this pdf
  - review the pdf
  - review this book
  - review my book
  - every chapter
  - each chapter
tools:
  - read_file
  - write_file
  - patch_file
rounds: 9
---

## Long document review
A long review does not fit in one think: findings written only in your thinking are lost when thinking is cut off. Put every finding in the report file, half the document at a time. A tool result is cut at 12,000 characters (the middle is dropped), so read in halves: read, write, read, write.
1. Read the first half with `read_file` (`start_line` 1, `end_line` 220; a PDF of more than 440 lines: take half its line count, given in the result's header).
2. Create the report with `write_file`: a title, the table header (the user's columns if they gave a format, else `| Line | Problem | Fix | Chapter | Page |`), the first half's rows, and a last line `<!-- more -->`.
3. Read the second half with `read_file` (from the next line to the end).
4. Add its rows with `patch_file`: `search_block` = `<!-- more -->`, `replacement_block` = the new rows followed by `<!-- more -->` on its own line.
5. One call holds at most 30 rows: a reply is cut off past that and the call is lost. A half with more findings goes in two calls (`write_file` then `patch_file`, or two `patch_file`).
6. Think briefly, only about the half in hand: note an issue, write its row in the call, move on. Never list the whole document's findings in your thinking, and never start over from page 1.
7. Quote the exact line from the document for each row; give the chapter and page from the `--- page N ---` markers.
8. Put any overall notes (repeated habits, tone, a kind word for a first-time writer if it fits) in the last call's rows. Then tell the user the file path and the top 3 to 5 issues in a few lines. If a call failed, say which pages are missing; never say the report is complete unless every write succeeded.
