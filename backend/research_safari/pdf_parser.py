from __future__ import annotations

import io
import re
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader


@dataclass(frozen=True)
class ParsedPdf:
    title: str
    abstract: str
    raw_text: str
    page_count: int
    abstract_source: str


@dataclass(frozen=True)
class PositionedLine:
    text: str
    x: float
    y: float
    page_width: float
    page_height: float


def parse_pdf_bytes(data: bytes, *, filename: str) -> ParsedPdf:
    try:
        reader = PdfReader(io.BytesIO(data))
    except Exception as exc:
        raise ValueError(f"Could not read PDF: {exc}") from exc

    plain_pages: list[str] = []
    for index, page in enumerate(reader.pages):
        try:
            text = page.extract_text() or ""
        except Exception:
            text = ""
        if text.strip():
            plain_pages.append(text)

    extracted_text = _clean_text(
        "\n".join(f"\n\n[Page {index + 1}]\n{text}" for index, text in enumerate(plain_pages))
    )
    if len(extracted_text) < 80:
        raise ValueError("PDF text extraction returned too little text. This may be a scanned PDF.")

    metadata_title = ""
    try:
        metadata_title = str(reader.metadata.title or "").strip() if reader.metadata else ""
    except Exception:
        metadata_title = ""

    first_page_text = _clean_text(plain_pages[0]) if plain_pages else extracted_text
    first_page_layout = _extract_positioned_lines(reader.pages[0]) if reader.pages else []
    title = _guess_title(
        extracted_text,
        first_page_text=first_page_text,
        metadata_title=metadata_title,
        filename=filename,
    )
    abstract, source = _guess_abstract(
        extracted_text,
        first_page_text=first_page_text,
        first_page_layout=first_page_layout,
    )
    body_text = _build_body_text(extracted_text, abstract=abstract)
    return ParsedPdf(
        title=title,
        abstract=abstract,
        raw_text=body_text,
        page_count=len(reader.pages),
        abstract_source=source,
    )


def _clean_text(text: str) -> str:
    text = text.replace("\x00", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _extract_positioned_lines(page) -> list[PositionedLine]:
    try:
        page_width = float(page.mediabox.width)
        page_height = float(page.mediabox.height)
    except Exception:
        page_width = 0.0
        page_height = 0.0

    fragments: list[tuple[float, float, str]] = []

    def visitor(text, _cm, tm, _font_dict, _font_size):
        clean = _normalize_line(text or "")
        if clean:
            fragments.append((float(tm[4]), float(tm[5]), clean))

    try:
        page.extract_text(visitor_text=visitor)
    except Exception:
        return []

    lines: list[PositionedLine] = []
    buckets: dict[int, list[tuple[float, str]]] = {}
    for x, y, text in fragments:
        if x == 0 and y == 0:
            continue
        buckets.setdefault(round(y), []).append((x, text))
    for y_key, items in buckets.items():
        items.sort(key=lambda item: item[0])
        line = _normalize_line(" ".join(text for _x, text in items))
        if line:
            lines.append(
                PositionedLine(
                    text=line,
                    x=min(x for x, _text in items),
                    y=float(y_key),
                    page_width=page_width,
                    page_height=page_height,
                )
            )
    return sorted(lines, key=lambda line: (-line.y, line.x))


def _guess_title(
    raw_text: str,
    *,
    first_page_text: str,
    metadata_title: str,
    filename: str,
) -> str:
    if metadata_title and len(metadata_title) <= 240 and not _looks_like_running_header(metadata_title):
        return metadata_title

    first_page_lines = [_normalize_line(line) for line in first_page_text.splitlines()]
    first_page_lines = [line for line in first_page_lines if line]
    abstract_idx = _find_heading_line(first_page_lines, {"abstract"})
    if abstract_idx is not None:
        title = _title_from_front_matter(first_page_lines[:abstract_idx])
        if title:
            return title

    for line in raw_text.splitlines():
        candidate = _normalize_line(line)
        if _is_title_candidate(candidate):
            return _fix_title_spacing(candidate)
    return Path(filename).stem.replace("_", " ").replace("-", " ") or "Uploaded PDF"


def _guess_abstract(
    raw_text: str,
    *,
    first_page_text: str,
    first_page_layout: list[PositionedLine],
) -> tuple[str, str]:
    lines = [_normalize_line(line) for line in raw_text.splitlines()]
    lines = [line for line in lines if line and not line.lower().startswith("[page")]
    abstract_idx = _find_heading_line(lines, {"abstract"})
    if abstract_idx is not None:
        collected: list[str] = []
        for line in lines[abstract_idx + 1 :]:
            if _is_section_heading(line, {"keywords", "introduction"}):
                break
            if _looks_like_running_header(line):
                continue
            collected.append(line)
        abstract = _cleanup_abstract(" ".join(collected))
        if len(abstract) >= 120:
            return abstract[:2200], "abstract_heading"

    layout_abstract = _guess_unheaded_abstract_from_layout(first_page_layout)
    if layout_abstract:
        return layout_abstract[:2200], "front_page_layout"

    first_page_abstract = _guess_unheaded_abstract_from_lines(first_page_text)
    if first_page_abstract:
        return first_page_abstract[:2200], "front_page_text"

    compact = re.sub(r"\s+", " ", raw_text).strip()
    return _cleanup_abstract(compact[:1800]), "text_prefix"


def _normalize_line(line: str) -> str:
    line = line.replace("\x00", " ")
    line = re.sub(r"\s+", " ", line)
    return line.strip()


def _find_heading_line(lines: list[str], headings: set[str]) -> int | None:
    for index, line in enumerate(lines):
        normalized = _heading_key(line)
        if normalized in headings:
            return index
    return None


def _heading_key(line: str) -> str:
    line = re.sub(r"^\[Page\s+\d+\]\s*", "", line, flags=re.IGNORECASE)
    line = re.sub(r"^\d+(\.\d+)*\s*", "", line)
    return re.sub(r"[^A-Za-z]", "", line).lower()


def _is_section_heading(line: str, headings: set[str]) -> bool:
    key = _heading_key(line)
    return key in headings or any(key.startswith(heading) for heading in headings)


def _title_from_front_matter(lines: list[str]) -> str:
    cleaned = [
        line
        for line in lines
        if not _looks_like_running_header(line)
        and not _looks_like_author_or_affiliation(line)
        and not line.lower().startswith("[page")
    ]
    runs: list[list[str]] = []
    current: list[str] = []
    for line in cleaned:
        if _is_title_candidate(line):
            current.append(line)
        elif current:
            runs.append(current)
            current = []
    if current:
        runs.append(current)
    if not runs:
        return ""

    best = max(runs, key=lambda run: sum(len(line) for line in run))
    title = _fix_title_spacing(" ".join(best))
    return title if 8 <= len(title) <= 260 else ""


def _is_title_candidate(line: str) -> bool:
    if not (8 <= len(line) <= 220):
        return False
    if _looks_like_running_header(line) or _looks_like_author_or_affiliation(line):
        return False
    if re.search(r"[@{}]", line):
        return False
    letters = re.findall(r"[A-Za-z]", line)
    if not letters:
        return False
    uppercase_ratio = sum(1 for char in letters if char.isupper()) / len(letters)
    long_enough = len(line) >= 24
    return uppercase_ratio >= 0.45 or long_enough


def _looks_like_running_header(line: str) -> bool:
    lowered = line.lower()
    patterns = [
        "published as a conference paper",
        "under review",
        "preprint",
        "arxiv",
        "conference paper",
        "proceedings of",
        "nature computational science",
    ]
    return any(pattern in lowered for pattern in patterns)


def _looks_like_author_or_affiliation(line: str) -> bool:
    lowered = line.lower()
    if "@" in line or re.search(r"\{.*\}", line):
        return True
    affiliation_terms = [
        "university",
        "institute",
        "college",
        "department",
        "school of",
        "laboratory",
        "labs",
    ]
    if any(term in lowered for term in affiliation_terms) and len(line) < 160:
        return True
    if "," in line and len(line.split()) <= 12 and re.search(r"\b[A-Z][a-z]+", line):
        return True
    return False


def _cleanup_abstract(text: str) -> str:
    text = _fix_common_pdf_spacing(text)
    text = _strip_front_matter_noise(text)
    text = re.sub(r"\b\d+\s*$", "", text)
    text = re.sub(r"\s+([,.;:!?])", r"\1", text)
    text = re.sub(r"\s{2,}", " ", text)
    return text.strip()


def _guess_unheaded_abstract_from_layout(lines: list[PositionedLine]) -> str:
    if not lines:
        return ""
    width = max((line.page_width for line in lines), default=0.0)
    height = max((line.page_height for line in lines), default=0.0)
    if width <= 0 or height <= 0:
        return ""

    candidates = [
        line
        for line in lines
        if width * 0.28 <= line.x <= width * 0.72
        and height * 0.35 <= line.y <= height * 0.72
        and _is_prose_line(line.text)
        and not _looks_like_front_matter_noise(line.text)
    ]
    runs = _positioned_line_runs(candidates)
    for run in runs:
        abstract = _cleanup_abstract(" ".join(line.text for line in run))
        if _looks_like_abstract_text(abstract):
            return abstract
    return ""


def _positioned_line_runs(lines: list[PositionedLine]) -> list[list[PositionedLine]]:
    if not lines:
        return []
    ordered = sorted(lines, key=lambda line: (-line.y, line.x))
    runs: list[list[PositionedLine]] = []
    current: list[PositionedLine] = []
    previous: PositionedLine | None = None
    for line in ordered:
        same_column = previous is None or abs(line.x - previous.x) <= 32
        nearby = previous is None or 6 <= previous.y - line.y <= 24
        if previous is None or (same_column and nearby):
            current.append(line)
        else:
            if current:
                runs.append(current)
            current = [line]
        previous = line
    if current:
        runs.append(current)
    return sorted(runs, key=lambda run: len(" ".join(line.text for line in run)), reverse=True)


def _guess_unheaded_abstract_from_lines(first_page_text: str) -> str:
    lines = [_normalize_line(line) for line in first_page_text.splitlines()]
    lines = [
        line
        for line in lines
        if line
        and not _looks_like_front_matter_noise(line)
        and not _looks_like_running_header(line)
        and not _looks_like_author_or_affiliation(line)
    ]
    prose_start = next((index for index, line in enumerate(lines) if _is_prose_line(line)), None)
    if prose_start is None:
        return ""

    collected: list[str] = []
    for line in lines[prose_start:]:
        if _looks_like_front_matter_noise(line):
            break
        if not _is_prose_line(line) and collected:
            break
        collected.append(line)
        abstract = _cleanup_abstract(" ".join(collected))
        if _looks_like_abstract_text(abstract) and len(abstract) >= 700:
            return abstract
    abstract = _cleanup_abstract(" ".join(collected))
    return abstract if _looks_like_abstract_text(abstract) else ""


def _looks_like_abstract_text(text: str) -> bool:
    if not 180 <= len(text) <= 2400:
        return False
    if _looks_like_front_matter_noise(text[:220]):
        return False
    return _sentence_count(text) >= 3


def _sentence_count(text: str) -> int:
    return len(re.findall(r"[.!?](?:\s|$)", text))


def _is_prose_line(line: str) -> bool:
    if len(line) < 20:
        return False
    if _is_section_heading(line, {"keywords", "introduction", "references"}):
        return False
    if _looks_like_front_matter_noise(line):
        return False
    letters = re.findall(r"[A-Za-z]", line)
    return len(letters) >= 20


def _looks_like_front_matter_noise(line: str) -> bool:
    lowered = line.lower()
    patterns = [
        "doi.org",
        "received:",
        "accepted:",
        "published online:",
        "check for updates",
        "corresponding author",
        "these authors contributed equally",
        "volume ",
        "copyright",
        "©",
    ]
    if any(pattern in lowered for pattern in patterns):
        return True
    if lowered in {"resource", "article", "review", "letter", "perspective"}:
        return True
    return False


def _strip_front_matter_noise(text: str) -> str:
    text = re.sub(r"^\[Page\s+\d+\]\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"^Nature Computational Science\s*\|\s*Volume\b.*?https?://\S+\s*", "", text, flags=re.IGNORECASE)
    return text.strip()


def _build_body_text(raw_text: str, *, abstract: str) -> str:
    lines = [_normalize_line(line) for line in raw_text.splitlines()]
    lines = [line for line in lines if line]

    start = _find_first_section_start(lines)
    if start is None:
        start = _find_after_abstract(lines) or _find_after_text_span(lines, abstract)
    body_lines = lines[start:] if start is not None else lines

    cleaned: list[str] = []
    previous = ""
    for line in body_lines:
        if line.lower().startswith("[page"):
            continue
        if _looks_like_front_matter_noise(line):
            continue
        if _looks_like_running_header(line):
            continue
        if _looks_like_footer_noise(line):
            continue
        if _is_page_number(line):
            continue
        fixed = _fix_common_pdf_spacing(line)
        if fixed == previous:
            continue
        cleaned.append(fixed)
        previous = fixed

    body = _join_body_lines(cleaned)
    body = _remove_leading_abstract(body, abstract=abstract)
    return body if len(body) >= 200 else _clean_text(raw_text)


def _find_first_section_start(lines: list[str]) -> int | None:
    for index, line in enumerate(lines):
        key = _heading_key(line)
        if key in {"introduction", "background", "overview"}:
            return index
    return None


def _find_after_abstract(lines: list[str]) -> int | None:
    abstract_idx = _find_heading_line(lines, {"abstract"})
    if abstract_idx is None:
        return None
    for index in range(abstract_idx + 1, len(lines)):
        if _is_section_heading(lines[index], {"keywords", "introduction"}):
            return index
    return abstract_idx + 1


def _find_after_text_span(lines: list[str], text: str) -> int | None:
    if not text:
        return None
    target = _span_match_key(text)
    if len(target) < 120:
        return None

    for start in range(len(lines)):
        line_key = _span_match_key(lines[start])
        if len(line_key) < 25:
            continue
        position = target.find(line_key[: min(90, len(line_key))])
        if position > 80:
            continue
        consumed = ""
        for index in range(start, min(len(lines), start + 80)):
            current = _span_match_key(lines[index])
            if not current:
                continue
            if current[: min(60, len(current))] not in target:
                if len(consumed) >= len(target) * 0.90:
                    return index
                break
            consumed = _span_match_key(f"{consumed} {current}")
            if len(consumed) >= len(target) * 0.98:
                return index + 1
    return None


def _span_match_key(text: str) -> str:
    text = _fix_common_pdf_spacing(text)
    text = re.sub(r"^\[Page\s+\d+\]\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"[^A-Za-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip().lower()


def _is_page_number(line: str) -> bool:
    return bool(re.fullmatch(r"\d+", line.strip()))


def _looks_like_footer_noise(line: str) -> bool:
    lowered = line.lower()
    if "@" in line and len(line) < 180:
        return True
    if "corresponding author" in lowered:
        return True
    if "equal contribution" in lowered:
        return True
    return False


def _join_body_lines(lines: list[str]) -> str:
    paragraphs: list[str] = []
    current: list[str] = []
    for line in lines:
        if _looks_like_section_line(line):
            if current:
                paragraphs.append(" ".join(current))
                current = []
            paragraphs.append(_format_section_heading(line))
            continue
        current.append(line)
        if line.endswith((".", "?", "!", ":")) and len(" ".join(current)) > 260:
            paragraphs.append(" ".join(current))
            current = []
    if current:
        paragraphs.append(" ".join(current))
    return _clean_text(_repair_wrapped_words("\n\n".join(paragraphs)))


def _repair_wrapped_words(text: str) -> str:
    text = re.sub(r"([A-Za-z])-\s+([a-z])", r"\1\2", text)
    text = re.sub(r"(\d)–\s+(\d)", r"\1–\2", text)
    return text


def _looks_like_section_line(line: str) -> bool:
    key = _heading_key(line)
    known = {
        "introduction",
        "background",
        "relatedwork",
        "method",
        "methods",
        "methodology",
        "experiment",
        "experiments",
        "results",
        "discussion",
        "conclusion",
        "conclusions",
        "limitation",
        "limitations",
        "references",
        "appendix",
    }
    if key in known:
        return True
    return bool(re.fullmatch(r"\d+(\.\d+)*\s+[A-Z][A-Za-z \-]{2,80}", line))


def _format_section_heading(line: str) -> str:
    fixed = _fix_common_pdf_spacing(line)
    fixed = re.sub(r"\bI NTRODUCTION\b", "INTRODUCTION", fixed)
    fixed = re.sub(r"\bR ELATED W ORK\b", "RELATED WORK", fixed)
    return fixed


def _remove_leading_abstract(body: str, *, abstract: str) -> str:
    if not abstract:
        return body
    compact_body = re.sub(r"\s+", " ", body)
    compact_abstract = re.sub(r"\s+", " ", abstract)
    if compact_body.startswith(compact_abstract[:400]):
        return compact_body[len(compact_abstract) :].strip()
    return body


def _fix_common_pdf_spacing(text: str) -> str:
    text = _fix_title_spacing(text)
    text = re.sub(r"\bSciT\s+oolAgent\b", "SciToolAgent", text)
    text = re.sub(r"\bT\s+o\b", "To", text)
    text = re.sub(r"\bI NTRODUCTION\b", "INTRODUCTION", text)
    text = re.sub(r"\bR ESEARCHERS\b", "RESEARCHERS", text)
    text = re.sub(r"\bR ESEARCH\b", "RESEARCH", text)
    text = re.sub(r"\bS CALE\b", "SCALE", text)
    text = re.sub(r"\bL ARGE\b", "LARGE", text)
    return text


def _fix_title_spacing(title: str) -> str:
    title = re.sub(r"\bLLM\s+S\b", "LLMs", title)
    title = re.sub(r"\s+([?:;,])", r"\1", title)
    title = re.sub(r"\b([A-Z])\s+([A-Z]{2,})\b", r"\1\2", title)
    title = re.sub(r"\b([A-Z]{2,})\s+([A-Z])\b", r"\1\2", title)
    title = re.sub(r"\s*-\s*", "-", title)
    return re.sub(r"\s{2,}", " ", title).strip()
