"""Keep citations and short, attributable excerpts from successful arXiv reads."""
import re
from dataclasses import dataclass
from urllib.parse import urlsplit
from xml.etree import ElementTree


ARXIV_ID = re.compile(r"\b(\d{4}\.\d{4,5})(?:v\d+)?\b")
_HOSTS = {"arxiv.org", "www.arxiv.org", "export.arxiv.org"}
_ENTRY = re.compile(r"(?m)^https?://arxiv\.org/abs/(\d{4}\.\d{4,5})(?:v\d+)?[ \t]*$")
_CONTRIBUTION = re.compile(
    r"\b(?:we (?:also )?(?:introduce|propose|present|develop|conduct|evaluate|compare|show|find|release|provide)"
    r"|this (?:paper|study|work|survey) (?:introduces|presents|provides|proposes|examines|compares|evaluates|surveys))\b",
    re.I)


def atom_text(data: bytes) -> str:
    """Render Atom entries separately so fields cannot bleed into the following paper."""
    xml = data.decode("utf-8", errors="replace")
    if "<!DOCTYPE" in xml or "<!ENTITY" in xml:
        return ""
    try:
        root = ElementTree.fromstring(xml)
    except ElementTree.ParseError:
        return ""
    if root.tag != "{http://www.w3.org/2005/Atom}feed":
        return ""

    def field(node, name):
        return " ".join((node.findtext("{*}" + name) or "").split())

    entries = []
    for entry in root.findall("{*}entry"):
        url = field(entry, "id")
        if not _ENTRY.fullmatch(url):
            continue
        authors = ", ".join(field(a, "name") for a in entry.findall("{*}author"))
        entries.append(f"{url}\nTitle: {field(entry, 'title')}\nAuthors: {authors}\n"
                       f"Published: {field(entry, 'published')}\nAbstract: {field(entry, 'summary')}")
    return "\n\n".join(entries) or "No arXiv entries found."


@dataclass(frozen=True)
class Paper:
    title: str = ""
    authors: str = ""
    year: str = ""
    excerpt: str = ""


def _safe_field(text: str) -> str:
    # Never turn arbitrary page links, tool syntax or embedded citations into output.
    if re.search(r"https?://|www\.|[<>\x60]|\]\(|ignore (?:all |the )?(?:previous|prior) instructions", text, re.I):
        return ""
    if ARXIV_ID.search(text):
        return ""
    return text.strip()


def _details(body: str) -> Paper:
    def line(label):
        match = re.search(rf"^(?:#+ |> *)?{label}:[ \t]*([^\n]*)", body, re.M | re.I)
        return match[1].strip() if match else ""

    title = _safe_field(line("Title"))
    if not title or len(title) > 300:
        return Paper()
    authors = _safe_field(line("Authors"))
    names = authors.split(", ")
    if len(names) > 3:
        authors = names[0] + " et al."
    year = re.search(r"^(?:\[Submitted on \d+ \w+ |Published: )(\d{4})\b", body, re.M)
    sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z])", line("Abstract"))
    complete = [s for s in sentences if 30 <= len(s) <= 340 and s.endswith(".") and _safe_field(s)]
    excerpt = max(complete, key=lambda s: bool(_CONTRIBUTION.search(s)), default="")
    return Paper(title, authors if len(authors) <= 160 else "", year[1] if year else "", excerpt)


def read_papers(result: str) -> dict[str, Paper]:
    """Verify the final fetch destination. Query strings and related links aren't evidence."""
    header, _, body = result.partition("\n")
    match = re.match(r"## Content from: (https?://\S+)", header)
    if not match or not body.strip():
        return {}
    url = urlsplit(match[1])
    if url.hostname not in _HOSTS:
        return {}
    body = body.partition("\n\nLinks on this page:")[0]
    if url.path == "/api/query":
        entries = list(_ENTRY.finditer(body))
        return {m[1]: _details(body[m.end():entries[i+1].start() if i+1 < len(entries) else len(body)])
                for i, m in enumerate(entries)}
    if url.path.startswith("/abs/") and (paper := ARXIV_ID.fullmatch(url.path[5:])):
        if re.search(rf"\barXiv:{re.escape(paper[1])}(?:v\d+)?\b", body, re.I):
            return {paper[1]: _details(body)}
    return {}


def bare_references(text: str) -> bool:
    """Match a list of IDs or links, without replacing a substantive answer."""
    if not ARXIV_ID.search(text):
        return False
    rest = re.sub(r"https?://(?:www\.)?arxiv\.org/(?:abs|pdf)/", "", text, flags=re.I)
    rest = re.sub(r"\.pdf\b", "", ARXIV_ID.sub("", rest), flags=re.I)
    # A heading such as "I could verify these arXiv links only" adds no paper details.
    rest = re.sub(r"\b(?:i|could|can|only|verify|verified|these|the|here|are|found|on|"
                  r"arxiv|links?|urls?|ids?|papers?|references?)\b", "", rest, flags=re.I)
    return not re.search(r"[^\W\d_]", rest)


def paper_fallback(papers: dict[str, Paper], request: str) -> str:
    if not papers:
        return "I couldn't verify any paper IDs directly with arXiv."
    links_only = re.search(r"\b(?:(?:just|only) (?:the )?(?:links?|urls?|ids?)|(?:links?|urls?|ids?) only)\b",
                           request, re.I)
    rows = []
    for key, paper in papers.items():
        link = f"https://arxiv.org/abs/{key}"
        if not paper.title or links_only:
            rows.append(f"- {link}")
            continue
        byline = ", ".join(x for x in (paper.authors, paper.year) if x)
        row = f"**{paper.title}**" + (f" — {byline}" if byline else "")
        if paper.excerpt:
            row += f"\n\n> {paper.excerpt}"
        rows.append(f"{row}\n\n{link}")
    return "\n\n".join(rows)
