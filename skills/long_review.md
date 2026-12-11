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
rounds: 17
---

## Long document review
Start each requested review at line 1, including a repeat review. Use this turn's requested output path.
1. Read source lines 1–80 with `read_file`. Use the actual start, end and total from the result header. If the result was cut or the batch has too many findings for one write, retry from the same start with a smaller range.
2. Create a Markdown report with `write_file`, `overwrite=false`, a title, and the requested columns (default `| Line | Problem | Fix | Chapter | Page |`). Copy the exact source line number before `|` into the Line column and leave that prefix out of quotes. Cite the page or chapter when visible. End with a line such as `<!-- reviewed lines 1-80 -->` using the actual range, even when there are no findings.
3. Read the next batch from the line after the saved range. Append only its new section and checkpoint with `write_file` (`append=true`). Use the same source and report paths throughout the turn.
4. Think briefly about the current batch and put findings directly in the write. After the last batch, give the report path and the main issues. If progress is incomplete, use the verified saved range to tell the user where to resume.
