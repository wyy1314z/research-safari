from __future__ import annotations

from pathlib import Path
import uuid

from fastapi import Cookie, Depends, File, Header, HTTPException, Response, UploadFile
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .auth import (
    SESSION_COOKIE,
    authenticate_user,
    create_session,
    create_user,
    delete_session,
    ensure_default_user,
    get_user_by_bearer_token,
    get_user_by_session,
    rotate_api_token,
)
from .config import save_openai_config_to_env, settings
from .db import get_conn, init_db
from .models import (
    AuthRequest,
    AuthResponse,
    Creature,
    CreatureCaptureRequest,
    EcoPoolResponse,
    FusionRecipeRequest,
    FusionRunResponse,
    HabitatBuildResponse,
    HealthResponse,
    HistoryResponse,
    Hypothesis,
    LLMConfigRequest,
    LLMConfigResponse,
    LiteratureImportRequest,
    LiteratureRecommendationResponse,
    Paper,
    PaperCreate,
    PaperPdfUploadResponse,
    PaperHabitat,
    UserPublic,
)
from .pdf_parser import parse_pdf_bytes
from .repositories import (
    create_paper,
    get_ecopool,
    get_habitat_by_paper,
    get_paper,
    list_hypotheses,
    list_creatures,
    list_papers,
    get_creatures_by_ids,
    update_creature_capture,
)
from .literature_search import recommend_for_creature, recommend_for_paper
from .services import build_paper_habitat, run_fusion_recipe


app = FastAPI(
    title="Research Safari MVP API",
    version="0.1.0",
)

STATIC_DIR = Path(__file__).resolve().parent / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.on_event("startup")
def on_startup() -> None:
    init_db()
    with get_conn() as conn:
        ensure_default_user(conn)


def _public_user(row) -> UserPublic:
    return UserPublic(id=row["id"], username=row["username"], created_at=row["created_at"])


def current_user(
    session_id: str | None = Cookie(default=None, alias=SESSION_COOKIE),
    authorization: str | None = Header(default=None),
):
    token = None
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1].strip()
    with get_conn() as conn:
        user = get_user_by_bearer_token(conn, token) if token else None
        if not user:
            user = get_user_by_session(conn, session_id)
        if not user:
            raise HTTPException(status_code=401, detail="Login required")
        return dict(user)


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(
        status="ok",
        app=settings.app_name,
        database_path=str(settings.database_path),
        llm_provider=settings.llm_provider,
        model_configured=settings.has_openai_credentials,
        openai_base_url=settings.openai_base_url,
        model=settings.model or "",
    )


@app.get("/config/llm", response_model=LLMConfigResponse)
def get_llm_config_endpoint() -> LLMConfigResponse:
    return _llm_config_response()


@app.post("/config/llm", response_model=LLMConfigResponse)
def save_llm_config_endpoint(payload: LLMConfigRequest) -> LLMConfigResponse:
    api_key = payload.openai_api_key.strip()
    base_url = payload.openai_base_url.strip().rstrip("/")
    model = payload.model.strip()
    if not api_key or not base_url or not model:
        raise HTTPException(status_code=400, detail="OPENAI_API_KEY, OPENAI_BASE_URL and RESEARCH_SAFARI_MODEL are required")
    if not (base_url.startswith("http://") or base_url.startswith("https://")):
        raise HTTPException(status_code=400, detail="OPENAI_BASE_URL must start with http:// or https://")
    saved_path = save_openai_config_to_env(api_key=api_key, base_url=base_url, model=model)
    return _llm_config_response(saved_path=str(saved_path))


def _llm_config_response(saved_path: str = "") -> LLMConfigResponse:
    api_key = settings.openai_api_key or ""
    preview = f"{api_key[:6]}...{api_key[-4:]}" if len(api_key) > 12 else ("已填写" if api_key else "")
    return LLMConfigResponse(
        configured=settings.has_openai_credentials,
        openai_base_url=settings.openai_base_url,
        model=settings.model or "",
        api_key_preview=preview,
        saved_path=saved_path,
    )


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.post("/auth/register", response_model=AuthResponse)
def register_endpoint(payload: AuthRequest, response: Response) -> AuthResponse:
    with get_conn() as conn:
        try:
            user, token = create_user(conn, payload.username, payload.password)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        session_id = create_session(conn, user["id"])
        response.set_cookie(SESSION_COOKIE, session_id, httponly=True, samesite="lax")
        return AuthResponse(user=_public_user(user), api_token=token)


@app.post("/auth/login", response_model=AuthResponse)
def login_endpoint(payload: AuthRequest, response: Response) -> AuthResponse:
    with get_conn() as conn:
        user = authenticate_user(conn, payload.username, payload.password)
        if not user:
            raise HTTPException(status_code=401, detail="Invalid username or password")
        session_id = create_session(conn, user["id"])
        token = rotate_api_token(conn, user["id"])
        response.set_cookie(SESSION_COOKIE, session_id, httponly=True, samesite="lax")
        return AuthResponse(user=_public_user(user), api_token=token)


@app.post("/auth/logout")
def logout_endpoint(
    response: Response,
    session_id: str | None = Cookie(default=None, alias=SESSION_COOKIE),
) -> dict[str, str]:
    if session_id:
        with get_conn() as conn:
            delete_session(conn, session_id)
    response.delete_cookie(SESSION_COOKIE)
    return {"status": "ok"}


@app.get("/auth/me", response_model=UserPublic)
def me_endpoint(user=Depends(current_user)) -> UserPublic:
    return _public_user(user)


@app.post("/papers", response_model=Paper)
def create_paper_endpoint(payload: PaperCreate, user=Depends(current_user)) -> Paper:
    with get_conn() as conn:
        return create_paper(conn, payload, user_id=user["id"])


@app.post("/papers/import-literature", response_model=Paper)
def import_literature_endpoint(payload: LiteratureImportRequest, user=Depends(current_user)) -> Paper:
    article = payload.article
    authors = ", ".join(article.authors[:8])
    metadata = " | ".join(
        part
        for part in [
            article.venue,
            str(article.publication_year or ""),
            article.publication_date,
            article.doi,
            article.url,
        ]
        if part
    )
    abstract = article.abstract.strip()
    raw_text = "\n\n".join(
        part
        for part in [
            article.title,
            f"Authors: {authors}" if authors else "",
            f"Source: {metadata}" if metadata else "",
            f"Abstract:\n{abstract}" if abstract else "",
            "Imported from Literature Scout. OpenAlex did not provide a usable abstract; please paste the paper abstract or a short excerpt before generating Habitat." if not abstract else "",
        ]
        if part
    )
    with get_conn() as conn:
        return create_paper(
            conn,
            PaperCreate(
                title=article.title,
                abstract=abstract,
                raw_text=raw_text,
            ),
            user_id=user["id"],
        )


@app.post("/papers/upload-pdf", response_model=PaperPdfUploadResponse)
async def upload_pdf_endpoint(
    file: UploadFile = File(...),
    user=Depends(current_user),
) -> PaperPdfUploadResponse:
    filename = file.filename or "uploaded.pdf"
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported")

    data = await file.read()
    max_bytes = settings.max_pdf_upload_mb * 1024 * 1024
    if len(data) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"PDF is larger than {settings.max_pdf_upload_mb} MB",
        )

    try:
        parsed = parse_pdf_bytes(data, filename=filename)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    with get_conn() as conn:
        paper = create_paper(
            conn,
            PaperCreate(
                title=parsed.title,
                abstract=parsed.abstract,
                raw_text=parsed.raw_text,
            ),
            user_id=user["id"],
        )

    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    safe_name = f"{paper.id}_{uuid.uuid4().hex[:8]}.pdf"
    saved_path = settings.upload_dir / safe_name
    saved_path.write_bytes(data)
    return PaperPdfUploadResponse(
        paper=paper,
        filename=filename,
        saved_path=str(saved_path),
        page_count=parsed.page_count,
        extracted_characters=len(parsed.raw_text),
        abstract_source=parsed.abstract_source,
    )


@app.get("/papers", response_model=list[Paper])
def list_papers_endpoint(user=Depends(current_user)) -> list[Paper]:
    with get_conn() as conn:
        return list_papers(conn, user_id=user["id"])


@app.get("/papers/{paper_id}", response_model=Paper)
def get_paper_endpoint(paper_id: str, user=Depends(current_user)) -> Paper:
    with get_conn() as conn:
        paper = get_paper(conn, paper_id, user_id=user["id"])
        if not paper:
            raise HTTPException(status_code=404, detail="Paper not found")
        return paper


@app.get("/papers/{paper_id}/recommendations", response_model=LiteratureRecommendationResponse)
def recommend_papers_for_paper_endpoint(
    paper_id: str,
    limit: int = 5,
    x_openalex_api_key: str | None = Header(default=None),
    x_openalex_email: str | None = Header(default=None),
    user=Depends(current_user),
) -> LiteratureRecommendationResponse:
    with get_conn() as conn:
        paper = get_paper(conn, paper_id, user_id=user["id"])
        if not paper:
            raise HTTPException(status_code=404, detail="Paper not found")
        return recommend_for_paper(
            paper,
            limit=limit,
            openalex_api_key=x_openalex_api_key,
            openalex_email=x_openalex_email,
        )


@app.post("/papers/{paper_id}/habitat", response_model=HabitatBuildResponse)
def build_habitat_endpoint(
    paper_id: str,
    force: bool = False,
    user=Depends(current_user),
) -> HabitatBuildResponse:
    with get_conn() as conn:
        try:
            return build_paper_habitat(conn, paper_id=paper_id, user_id=user["id"], force=force)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Habitat build failed: {exc}") from exc


@app.get("/papers/{paper_id}/habitat", response_model=PaperHabitat)
def get_habitat_endpoint(paper_id: str, user=Depends(current_user)) -> PaperHabitat:
    with get_conn() as conn:
        habitat = get_habitat_by_paper(conn, paper_id, user_id=user["id"])
        if not habitat:
            raise HTTPException(status_code=404, detail="Paper habitat not found")
        return habitat


@app.get("/creatures", response_model=list[Creature])
def list_creatures_endpoint(
    paper_id: str | None = None,
    status: str | None = None,
    user=Depends(current_user),
) -> list[Creature]:
    with get_conn() as conn:
        return list_creatures(conn, paper_id=paper_id, status=status, user_id=user["id"])


@app.get("/ecopool", response_model=EcoPoolResponse)
def get_ecopool_endpoint(
    research_domain: str | None = None,
    creature_role: str | None = None,
    topic_cluster: str | None = None,
    discipline_topic: str | None = None,
    paper_topic: str | None = None,
    creature_topic: str | None = None,
    q: str | None = None,
    user=Depends(current_user),
) -> EcoPoolResponse:
    with get_conn() as conn:
        return get_ecopool(
            conn,
            research_domain=research_domain,
            creature_role=creature_role,
            topic_cluster=topic_cluster,
            discipline_topic=discipline_topic,
            paper_topic=paper_topic,
            creature_topic=creature_topic,
            q=q,
            user_id=user["id"],
        )


@app.post("/creatures/{creature_id}/capture", response_model=Creature)
def capture_creature_endpoint(
    creature_id: str,
    payload: CreatureCaptureRequest,
    user=Depends(current_user),
) -> Creature:
    with get_conn() as conn:
        creature = update_creature_capture(
            conn,
            creature_id=creature_id,
            payload=payload,
            user_id=user["id"],
        )
        if not creature:
            raise HTTPException(status_code=404, detail="Creature not found")
        return creature


@app.get("/creatures/{creature_id}/recommendations", response_model=LiteratureRecommendationResponse)
def recommend_papers_for_creature_endpoint(
    creature_id: str,
    limit: int = 5,
    x_openalex_api_key: str | None = Header(default=None),
    x_openalex_email: str | None = Header(default=None),
    user=Depends(current_user),
) -> LiteratureRecommendationResponse:
    with get_conn() as conn:
        creatures = get_creatures_by_ids(conn, [creature_id], user_id=user["id"])
        if not creatures:
            raise HTTPException(status_code=404, detail="Creature not found")
        return recommend_for_creature(
            creatures[0],
            limit=limit,
            openalex_api_key=x_openalex_api_key,
            openalex_email=x_openalex_email,
        )


@app.post("/fusion/recipes", response_model=FusionRunResponse)
def run_fusion_endpoint(payload: FusionRecipeRequest, user=Depends(current_user)) -> FusionRunResponse:
    with get_conn() as conn:
        try:
            return run_fusion_recipe(conn, payload=payload, user_id=user["id"])
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Fusion failed: {exc}") from exc


@app.get("/hypotheses", response_model=list[Hypothesis])
def list_hypotheses_endpoint(user=Depends(current_user)) -> list[Hypothesis]:
    with get_conn() as conn:
        return list_hypotheses(conn, user_id=user["id"])


@app.get("/history", response_model=HistoryResponse)
def history_endpoint(user=Depends(current_user)) -> HistoryResponse:
    with get_conn() as conn:
        return HistoryResponse(
            papers=list_papers(conn, user_id=user["id"]),
            creatures=list_creatures(conn, user_id=user["id"]),
            hypotheses=list_hypotheses(conn, user_id=user["id"]),
        )
