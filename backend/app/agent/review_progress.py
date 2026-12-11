"""Track source ranges delivered to the model and checkpointed in a review report."""

import os
import re
from dataclasses import dataclass, field

from app.agent.tools.doc_readers import CUT_RE


_READ_RANGE = re.compile(r"^\[Lines (\d+)-(\d+)(?: of (\d+))? in '.*'\]$")
_CHECKPOINT = re.compile(r"^<!-- reviewed lines ([0-9]{1,10})-([0-9]{1,10}) -->\r?$", re.MULTILINE)
_BATCH_LINES = 80


@dataclass
class ReviewProgress:
    workspace: str
    source: str = ""
    report: str = ""
    total: int | None = None
    saved_through: int = 0
    saved_batches: list[tuple[int, int]] = field(default_factory=list)
    reads: dict[str, tuple[int, int]] = field(default_factory=dict)
    delivered_through: int = 0
    retried: bool = False
    extraction_incomplete: bool = False

    def _path(self, path: str) -> str:
        return os.path.normcase(os.path.abspath(os.path.join(self.workspace, path.strip())))

    @property
    def incomplete(self) -> bool:
        return bool(self.source and (self.total != self.saved_through or self.extraction_incomplete))

    @property
    def ready_to_write(self) -> bool:
        return self.delivered_through > self.saved_through

    def status(self) -> str:
        if not self.source:
            return ""
        if self.incomplete:
            saved = (f"Saved batches through source line {self.saved_through} in `{self.report}`."
                     if self.saved_through else "No report batches were verified.")
            remaining = (f"Unverified source lines: {self.saved_through + 1}–{self.total}."
                         if self.total is not None and self.saved_through < self.total else "")
            if self.extraction_incomplete:
                remaining += " The source extraction omitted some content."
            elif self.total is None:
                remaining = " The end of the source was not verified."
            return f"Review incomplete. {saved} {remaining.strip()}".rstrip()
        return f"Saved review batches for source lines 1–{self.total} in `{self.report}`."

    def next_step(self) -> str:
        if self.report and self.total == self.saved_through:
            return self.status()
        first = self.saved_through + 1
        last = self._contiguous_end()
        if last >= first:
            action = "append to the same report (append=true)" if self.report else "create the report"
            return f"Use write_file to {action} with findings and the marker <!-- reviewed lines {first}-{last} -->."
        return f"Read the next source batch from line {first}."

    def _contiguous_end(self) -> int:
        through = self.saved_through
        for first, last in sorted(self.reads.values()):
            if first > through + 1:
                break
            through = max(through, last)
        return through

    def _valid_batches(self, batches: list[tuple[int, int]]) -> bool:
        next_line = self.saved_through + 1
        for first, last in batches:
            if first != next_line or not first <= last <= self.delivered_through:
                return False
            next_line = last + 1
        return bool(batches)

    def prepare_write(self, args: dict) -> tuple[dict, str | None]:
        """Return the exact report write that may be approved, or a repair hint."""
        path = args.get("file_path")
        content = args.get("content")
        if not isinstance(path, str) or not isinstance(content, str):
            return args, None   # the ordinary schema validator handles invalid types
        matches = list(_CHECKPOINT.finditer(content))
        same_report = bool(self.report and self._path(path) == self._path(self.report))
        if not (matches or same_report):
            return args, None
        if self.source and self._path(path) == self._path(self.source):
            return args, "Save the findings in a separate report file. " + self.next_step()
        if self.report and not same_report:
            return args, f"Continue the review in `{self.report}`. " + self.next_step()
        if not self.report and args.get("append"):
            return args, "Start this review with a new report and append after the first saved batch. " + self.next_step()
        batches = [(int(m[1]), int(m[2])) for m in matches]
        if same_report and self.saved_batches and batches[:len(self.saved_batches)] == self.saved_batches:
            # The model sometimes regenerates the saved sections along with the new batch.
            # Drop that already-committed prefix before the exact append is shown for approval.
            prefix_count = len(self.saved_batches)
            content = content[matches[prefix_count - 1].end():].lstrip("\r\n")
            batches = batches[prefix_count:]
        if not self._valid_batches(batches):
            return args, "Save only contiguous source lines that have been read in this review. " + self.next_step()
        if same_report:
            return {**args, "content": content, "append": True, "overwrite": False}, None
        return args, None

    def read_args(self, args: dict) -> dict:
        path = args.get("file_path")
        if not isinstance(path, str) or not path.strip():
            return args
        if self.source and self._path(path) != self._path(self.source):
            return args
        first, last = args.get("start_line"), args.get("end_line")
        if any(value is not None and type(value) is not int for value in (first, last)):
            return args
        first = first if first is not None else self.saved_through + 1
        limit = max(first, 1) + _BATCH_LINES - 1
        return {**args, "start_line": first, "end_line": min(last, limit) if last is not None else limit}

    def record(self, tool: str, args: dict, result: str, ok: bool, truncated: bool, call_id: str) -> str:
        path = str(args.get("file_path") or "")
        if not path:
            return ""
        if tool == "read_file" and (args.get("start_line") is not None or args.get("end_line") is not None):
            if self.source and self._path(path) != self._path(self.source):
                return ""
            if not ok:
                return "This batch cannot count toward coverage. Retry with a smaller line range."
            lines = result.split("\n", 2)
            if lines and lines[0].startswith("[Nothing at "):
                lines = lines[1:]
            match = _READ_RANGE.fullmatch(lines[0].rstrip("\r")) if lines else None
            if not match:
                return ""
            self.source = self.source or path
            first, last, total = match.groups()
            self.total = int(total) if total else self.total
            if truncated:
                return "This batch was truncated. Retry from the same line with a smaller range."
            self.extraction_incomplete |= bool(CUT_RE.search(result))
            self.reads[call_id] = (int(first), int(last))
            return self.next_step()

        if not self.source or not ok:
            return ""
        if tool in {"write_file", "patch_file", "delete_file"} and self._path(path) == self._path(self.source):
            self.reads.clear()
            self.delivered_through = 0
            self.saved_through = 0
            self.saved_batches.clear()
            self.total = None
            self.report = ""
            self.extraction_incomplete = False
            return "The source changed. Read it again from line 1 before claiming coverage."
        if tool in {"patch_file", "delete_file"} and self.report and self._path(path) == self._path(self.report):
            self.saved_through = 0
            self.saved_batches.clear()
            self.reads.clear()
            self.delivered_through = 0
            self.report = ""
            return "The tracked report changed outside the review workflow. Coverage must be re-established."
        if tool != "write_file":
            return ""
        append = args.get("append", False)
        same_report = bool(self.report and self._path(path) == self._path(self.report))
        batches = [(int(first), int(last)) for first, last in _CHECKPOINT.findall(args.get("content") or "")]
        if (same_report if append else not self.saved_through) and self._valid_batches(batches):
            self.report = path
            self.saved_through = batches[-1][1]
            self.saved_batches.extend(batches)
            return self.next_step() if self.incomplete else self.status()
        if same_report and not append and self.saved_through:
            self.saved_through = 0
            self.saved_batches.clear()
            self.reads.clear()
            self.delivered_through = 0
        return "This write did not verify a source batch. " + self.next_step()

    def check_context(self, messages: list[dict]) -> str:
        visible = {message.get("tool_call_id") for message in messages
                   if message.get("role") == "tool"
                   and "more chars cut to fit the context window" not in str(message.get("content"))}
        lost_batch = any(call not in visible and end > self.saved_through for call, (_, end) in self.reads.items())
        self.reads = {call: span for call, span in self.reads.items() if call in visible and span[1] > self.saved_through}
        self.delivered_through = self._contiguous_end()
        if lost_batch:
            return "The current review batch no longer fits in context. Retry with a smaller range. " + self.next_step()
        return ""

    def number_source_lines(self, call_id: str, content: str) -> str:
        span = self.reads.get(call_id)
        if span is None:
            return content
        first, last = span
        lines = content.splitlines(keepends=True)
        header_size = 2 if content.startswith("[Nothing at ") else 1
        end = header_size + last - first + 1
        numbered = [f"{number} | {line}" for number, line in enumerate(lines[header_size:end], first)]
        return "".join(lines[:header_size] + numbered + lines[end:])
