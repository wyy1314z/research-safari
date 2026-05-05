from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))

from research_safari.config import settings  # noqa: E402
from research_safari.db import get_conn, init_db  # noqa: E402
from research_safari.pdf_parser import parse_pdf_bytes  # noqa: E402
from research_safari.repositories import update_paper_content  # noqa: E402


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python scripts/reparse_uploaded_pdf.py <paper_id>")

    paper_id = sys.argv[1]
    matches = sorted(settings.upload_dir.glob(f"{paper_id}_*.pdf"))
    if not matches:
        raise SystemExit(f"No uploaded PDF found for {paper_id} in {settings.upload_dir}")

    pdf_path = matches[-1]
    parsed = parse_pdf_bytes(pdf_path.read_bytes(), filename=pdf_path.name)
    init_db()
    with get_conn() as conn:
        paper = update_paper_content(
            conn,
            paper_id=paper_id,
            title=parsed.title,
            abstract=parsed.abstract,
            raw_text=parsed.raw_text,
        )
    if not paper:
        raise SystemExit(f"Paper not found: {paper_id}")

    print(f"Reparsed {paper_id}")
    print(f"title={paper.title}")
    print(f"abstract_source={parsed.abstract_source}")
    print(f"abstract_chars={len(paper.abstract)}")
    print(f"raw_text_chars={len(paper.raw_text)}")


if __name__ == "__main__":
    main()
