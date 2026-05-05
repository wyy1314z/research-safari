from __future__ import annotations

import argparse
import getpass
import json
import os
from pathlib import Path
from urllib import error, request


TOKEN_PATH = Path.home() / ".research_safari_token"


def main() -> None:
    parser = argparse.ArgumentParser(description="Research Safari program client")
    parser.add_argument("--base-url", default="http://localhost:8010")
    sub = parser.add_subparsers(dest="command", required=True)

    login = sub.add_parser("login")
    login.add_argument("username")
    login.add_argument("--password")

    register = sub.add_parser("register")
    register.add_argument("username")
    register.add_argument("--password")

    sub.add_parser("me")
    sub.add_parser("papers")
    sub.add_parser("ecopool")
    sub.add_parser("history")

    upload = sub.add_parser("upload-pdf")
    upload.add_argument("path")

    paper_recs = sub.add_parser("paper-recommendations")
    paper_recs.add_argument("paper_id")
    paper_recs.add_argument("--limit", type=int, default=5)

    creature_recs = sub.add_parser("creature-recommendations")
    creature_recs.add_argument("creature_id")
    creature_recs.add_argument("--limit", type=int, default=5)

    args = parser.parse_args()
    base_url = args.base_url.rstrip("/")

    if args.command in {"login", "register"}:
        password = args.password or getpass.getpass("Password: ")
        data = api_json(
            base_url,
            f"/auth/{args.command}",
            method="POST",
            payload={"username": args.username, "password": password},
            token=None,
        )
        token = data.get("api_token")
        if token:
            TOKEN_PATH.write_text(token, encoding="utf-8")
        print(json.dumps(data["user"], ensure_ascii=False, indent=2))
        print(f"token_saved={TOKEN_PATH}")
        return

    token = load_token()
    if args.command == "me":
        print_json(api_json(base_url, "/auth/me", token=token))
    elif args.command == "papers":
        papers = api_json(base_url, "/papers", token=token)
        print_json(
            [
                {
                    "id": paper["id"],
                    "title": paper["title"],
                    "created_at": paper["created_at"],
                    "abstract_chars": len(paper.get("abstract") or ""),
                    "raw_text_chars": len(paper.get("raw_text") or ""),
                }
                for paper in papers
            ]
        )
    elif args.command == "ecopool":
        print_json(api_json(base_url, "/ecopool", token=token))
    elif args.command == "history":
        history = api_json(base_url, "/history", token=token)
        print_json(
            {
                "papers": len(history["papers"]),
                "creatures": len(history["creatures"]),
                "hypotheses": len(history["hypotheses"]),
                "latest_papers": [
                    {
                        "id": paper["id"],
                        "title": paper["title"],
                        "created_at": paper["created_at"],
                    }
                    for paper in history["papers"][:10]
                ],
            }
        )
    elif args.command == "upload-pdf":
        print_json(upload_pdf(base_url, Path(args.path), token=token))
    elif args.command == "paper-recommendations":
        print_json(
            api_json(
                base_url,
                f"/papers/{args.paper_id}/recommendations?limit={args.limit}",
                token=token,
                extra_headers=openalex_headers(),
            )
        )
    elif args.command == "creature-recommendations":
        print_json(
            api_json(
                base_url,
                f"/creatures/{args.creature_id}/recommendations?limit={args.limit}",
                token=token,
                extra_headers=openalex_headers(),
            )
        )


def load_token() -> str:
    if not TOKEN_PATH.exists():
        raise SystemExit(f"Not logged in. Run: python scripts/research_safari_client.py login <username>")
    return TOKEN_PATH.read_text(encoding="utf-8").strip()


def api_json(
    base_url: str,
    path: str,
    *,
    method: str = "GET",
    payload: dict | None = None,
    token: str | None,
    extra_headers: dict | None = None,
):
    body = json.dumps(payload or {}).encode("utf-8") if method != "GET" else None
    headers = {"Content-Type": "application/json"}
    headers.update(extra_headers or {})
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = request.Request(base_url + path, data=body, headers=headers, method=method)
    try:
        with request.urlopen(req) as response:
            return json.loads(response.read().decode("utf-8"))
    except error.HTTPError as exc:
        raise SystemExit(exc.read().decode("utf-8")) from exc


def upload_pdf(base_url: str, path: Path, *, token: str):
    boundary = "----ResearchSafariBoundary"
    data = path.read_bytes()
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{path.name}"\r\n'
        "Content-Type: application/pdf\r\n\r\n"
    ).encode("utf-8") + data + f"\r\n--{boundary}--\r\n".encode("utf-8")
    headers = {
        "Content-Type": f"multipart/form-data; boundary={boundary}",
        "Authorization": f"Bearer {token}",
    }
    req = request.Request(base_url + "/papers/upload-pdf", data=body, headers=headers, method="POST")
    try:
        with request.urlopen(req) as response:
            return json.loads(response.read().decode("utf-8"))
    except error.HTTPError as exc:
        raise SystemExit(exc.read().decode("utf-8")) from exc


def openalex_headers() -> dict[str, str]:
    headers = {}
    api_key = os.getenv("RESEARCH_SAFARI_OPENALEX_API_KEY") or os.getenv("OPENALEX_API_KEY")
    email = os.getenv("RESEARCH_SAFARI_OPENALEX_EMAIL")
    if api_key:
        headers["X-OpenAlex-API-Key"] = api_key
    if email:
        headers["X-OpenAlex-Email"] = email
    return headers


def print_json(data) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
