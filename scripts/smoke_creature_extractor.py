from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))

from research_safari.auth import ensure_default_user, get_user_by_username  # noqa: E402
from research_safari.config import settings  # noqa: E402
from research_safari.db import get_conn, init_db  # noqa: E402
from research_safari.models import PaperCreate  # noqa: E402
from research_safari.repositories import create_paper  # noqa: E402
from research_safari.services import build_paper_habitat  # noqa: E402


def main() -> None:
    init_db()
    with get_conn() as conn:
        ensure_default_user(conn)
        user = get_user_by_username(conn, settings.default_username)
        assert user is not None
        paper = create_paper(
            conn,
            PaperCreate(
                title="Demo Paper: Spatial Immune Neighborhoods",
                abstract=(
                    "Spatial organization of immune cells may shape tumor response "
                    "to immunotherapy. We analyze cellular neighborhoods and propose "
                    "graph-based features for response prediction."
                ),
                raw_text="",
            ),
            user_id=user["id"],
        )
        result = build_paper_habitat(conn, paper_id=paper.id, user_id=user["id"])
        print(f"paper_id={paper.id}")
        print(f"habitat_id={result.habitat.id}")
        print(f"provider={result.provider}")
        print(f"creatures={len(result.habitat.creatures)}")
        for creature in result.habitat.creatures:
            print(f"- {creature.name} [{creature.type}] {creature.status}")


if __name__ == "__main__":
    main()
