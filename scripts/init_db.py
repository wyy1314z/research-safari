from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))

from research_safari.auth import ensure_default_user  # noqa: E402
from research_safari.config import settings  # noqa: E402
from research_safari.db import get_conn, init_db  # noqa: E402


def main() -> None:
    init_db()
    with get_conn() as conn:
        ensure_default_user(conn)
    print(f"Initialized SQLite database at {settings.database_path}")


if __name__ == "__main__":
    main()
