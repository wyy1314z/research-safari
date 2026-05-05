from __future__ import annotations

import re
import json
from datetime import datetime, timezone
from typing import Any
from urllib import error, parse, request

from .config import settings
from .models import Creature, LiteratureArticle, LiteratureRecommendationResponse, Paper


OPENALEX_WORKS_URL = "https://api.openalex.org/works"


QUERY_TRANSLATION_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("large language models", ("大语言模型", "大型语言模型", "llm", "llms", "语言模型")),
    ("research agents", ("研究代理", "科研代理", "科学代理", "research agent", "scientific agent")),
    ("scientific discovery", ("科学发现", "科研发现", "scientific discovery")),
    ("research idea generation", ("研究构思", "科研想法", "研究想法", "idea generation")),
    ("novelty feasibility evaluation", ("新颖性", "可行性", "novelty", "feasibility")),
    ("automated research", ("自动化研究", "自动化科研", "自动化执行")),
    ("tool use", ("工具调用", "工具使用", "多工具", "multitool", "tool use")),
    ("knowledge graph", ("知识图谱", "knowledge graph")),
    ("scientific workflow", ("科学工作流", "科研工作流", "scientific workflow")),
    ("natural language processing", ("自然语言处理", "nlp")),
    ("machine learning", ("机器学习", "machine learning")),
    ("artificial intelligence", ("人工智能", "ai", "artificial intelligence")),
    ("benchmark", ("基准测试", "benchmark")),
    ("evaluation", ("评估", "评价", "evaluation")),
    ("ai evaluation", ("人工智能评估", "ai评估", "能力评估", "能力测评")),
    ("llm evaluation", ("llm评估", "大语言模型评估", "语言模型评估")),
    ("rubric annotation", ("标注准则", "评分标准", "rubric")),
    ("human annotation", ("人工标注", "专家标注", "human annotation")),
    ("psychometrics", ("心理测量学", "psychometrics")),
    ("task taxonomy", ("任务分类", "任务实例", "task taxonomy")),
    ("prediction model", ("预测模型", "预测", "prediction model")),
    ("biomarker", ("生物标志物", "biomarker")),
    ("tumor microenvironment", ("肿瘤微环境", "tme", "tumor microenvironment")),
    ("immunotherapy response", ("免疫治疗反应", "免疫治疗应答", "治疗反应", "治疗应答", "immunotherapy")),
    ("spatial biology", ("空间生物学", "空间组学", "spatial biology", "spatial omics")),
    ("spatial organization", ("空间组织", "空间分布", "空间关系", "spatial organization")),
    ("cellular neighborhoods", ("细胞邻域", "cellular neighborhood", "cellular neighborhoods")),
    ("spatial immune niche", ("空间免疫生态位", "空间免疫邻域", "免疫生态位", "spatial immune niche")),
    ("graph based features", ("图特征", "图结构", "基于图", "graph-based", "graph feature")),
    ("computational pathology", ("计算病理学", "数字病理", "computational pathology")),
    ("single cell analysis", ("单细胞", "single-cell", "single cell")),
    ("multiomics", ("多组学", "multi-omics", "multiomics")),
    ("causal mechanism", ("因果机制", "机制链", "causal mechanism")),
    ("limitations", ("局限", "风险", "limitations")),
]

CHINESE_TOKEN_TRANSLATIONS: dict[str, str] = {
    "通用量表": "general scale measurement rubric",
    "需求水平": "requirement level",
    "标准": "standard",
    "准则": "rubric criteria",
    "能力剖面": "capability profile",
    "数据集": "dataset",
    "自动化": "automation",
    "验证": "validation",
    "方法": "method",
    "概念": "concept",
    "机制": "mechanism",
    "指标": "metric",
    "局限": "limitation",
}


def recommend_for_paper(
    paper: Paper,
    *,
    limit: int = 5,
    openalex_api_key: str | None = None,
    openalex_email: str | None = None,
) -> LiteratureRecommendationResponse:
    query = _paper_query(paper)
    return recommend_for_query(
        query,
        target_type="paper",
        target_id=paper.id,
        limit=limit,
        context_title=paper.title,
        openalex_api_key=openalex_api_key,
        openalex_email=openalex_email,
    )


def recommend_for_creature(
    creature: Creature,
    *,
    limit: int = 5,
    openalex_api_key: str | None = None,
    openalex_email: str | None = None,
) -> LiteratureRecommendationResponse:
    query = _creature_query(creature)
    return recommend_for_query(
        query,
        target_type="creature",
        target_id=creature.id,
        limit=limit,
        context_title=creature.name,
        openalex_api_key=openalex_api_key,
        openalex_email=openalex_email,
    )


def recommend_for_query(
    query: str,
    *,
    target_type: str = "query",
    target_id: str | None = None,
    limit: int = 5,
    context_title: str = "",
    openalex_api_key: str | None = None,
    openalex_email: str | None = None,
) -> LiteratureRecommendationResponse:
    safe_limit = max(1, min(20, int(limit or 5)))
    original_query = _compact_query(query)
    cleaned_query = _expand_query_to_english(original_query)
    if settings.literature_search_provider.lower() in {"mock", "fallback", "off"}:
        return LiteratureRecommendationResponse(
            target_type=target_type,
            target_id=target_id,
            query=cleaned_query,
            original_query=original_query,
            limit=safe_limit,
            provider="fallback",
            articles=_fallback_articles(cleaned_query, context_title=context_title, limit=safe_limit),
            generated_at=_now_iso(),
            warning="Literature search provider is configured as fallback/off.",
        )
    try:
        articles = _search_openalex(
            cleaned_query,
            limit=safe_limit,
            api_key=openalex_api_key,
            email=openalex_email,
        )
        return LiteratureRecommendationResponse(
            target_type=target_type,
            target_id=target_id,
            query=cleaned_query,
            original_query=original_query,
            limit=safe_limit,
            provider="openalex",
            articles=articles,
            generated_at=_now_iso(),
        )
    except Exception as exc:
        return LiteratureRecommendationResponse(
            target_type=target_type,
            target_id=target_id,
            query=cleaned_query,
            original_query=original_query,
            limit=safe_limit,
            provider="fallback",
            articles=_fallback_articles(cleaned_query, context_title=context_title, limit=safe_limit),
            generated_at=_now_iso(),
            warning=f"OpenAlex search failed: {exc}",
        )


def _search_openalex(
    query: str,
    *,
    limit: int,
    api_key: str | None = None,
    email: str | None = None,
) -> list[LiteratureArticle]:
    if not query:
        return []
    today = datetime.now(timezone.utc).date().isoformat()
    candidate_count = max(25, min(50, limit * 8))
    params = {
        "search": query,
        "sort": "relevance_score:desc",
        "per-page": str(candidate_count),
        "filter": f"from_publication_date:{datetime.now(timezone.utc).year - 5}-01-01,to_publication_date:{today}",
    }
    effective_api_key = (api_key or settings.openalex_api_key or "").strip()
    effective_email = (email or settings.openalex_email or "").strip()
    if effective_api_key:
        params["api_key"] = effective_api_key
    if effective_email:
        params["mailto"] = effective_email
    url = f"{OPENALEX_WORKS_URL}?{parse.urlencode(params)}"
    req = request.Request(url, headers={"User-Agent": _user_agent(effective_email)})
    try:
        with request.urlopen(req, timeout=15) as response:
            payload = response.read().decode("utf-8")
    except error.HTTPError as exc:
        raise RuntimeError(f"OpenAlex HTTP {exc.code}") from exc
    data = json.loads(payload)
    results = data.get("results") or []
    candidates = [_openalex_work_to_article(item, query=query) for item in results]
    candidates.sort(key=lambda article: article.publication_date or str(article.publication_year or ""), reverse=True)
    return candidates[:limit]


def _openalex_work_to_article(item: dict[str, Any], *, query: str) -> LiteratureArticle:
    authors = [
        (authorship.get("author") or {}).get("display_name", "")
        for authorship in item.get("authorships", [])[:6]
    ]
    primary_location = item.get("primary_location") or {}
    source = primary_location.get("source") or {}
    host_venue = item.get("host_venue") or {}
    doi = item.get("doi") or ""
    url = (
        primary_location.get("landing_page_url")
        or primary_location.get("pdf_url")
        or item.get("id")
        or doi
        or ""
    )
    return LiteratureArticle(
        title=_clean_text(item.get("title") or "Untitled work"),
        authors=[author for author in authors if author],
        venue=_clean_text(source.get("display_name") or host_venue.get("display_name") or ""),
        publication_year=item.get("publication_year"),
        publication_date=item.get("publication_date") or "",
        doi=doi,
        url=url,
        abstract=_abstract_from_inverted_index(item.get("abstract_inverted_index")),
        source="OpenAlex",
        relevance_note=f"按“{query[:80]}”检索并按发表日期倒序排序。",
    )


def _paper_query(paper: Paper) -> str:
    abstract_terms = _keywords(paper.abstract, max_terms=8)
    title = _clean_text(paper.title)
    return " ".join([title, *abstract_terms]).strip()


def _creature_query(creature: Creature) -> str:
    parts = [
        creature.name,
        creature.type,
        *creature.disciplines[:4],
        *_keywords(creature.summary, max_terms=8),
    ]
    return " ".join(part for part in parts if part).strip()


def _expand_query_to_english(query: str) -> str:
    text = _compact_query(query)
    lowered = text.lower()
    phrases: list[str] = []

    for english, triggers in QUERY_TRANSLATION_RULES:
        if any(trigger.lower() in lowered for trigger in triggers):
            phrases.append(english)

    for token, english in CHINESE_TOKEN_TRANSLATIONS.items():
        if token in text:
            phrases.append(english)

    phrases.extend(_english_phrases(text, max_terms=12))

    # OpenAlex works best with compact English concepts rather than long Chinese summaries.
    expanded = _unique_terms(phrases)
    if expanded:
        return _compact_query(" ".join(expanded))
    return text


def _english_phrases(text: str, *, max_terms: int) -> list[str]:
    phrases = re.findall(r"[A-Za-z][A-Za-z0-9-]*(?:[- ][A-Za-z0-9]+){0,3}", text or "")
    results: list[str] = []
    for phrase in phrases:
        cleaned = re.sub(r"\s+", " ", phrase).strip(" -").lower()
        if len(cleaned) < 4:
            continue
        if cleaned in {"concept", "method", "mechanism", "dataset", "metric", "limitation"}:
            continue
        results.append(cleaned)
        if len(results) >= max_terms:
            break
    return results


def _unique_terms(values: list[str]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for value in values:
        key = _compact_query(value).lower()
        if key and key not in seen:
            seen.add(key)
            result.append(_compact_query(value))
    return result[:18]


def _keywords(text: str, *, max_terms: int) -> list[str]:
    tokens = re.findall(r"[A-Za-z][A-Za-z0-9-]{3,}|[\u4e00-\u9fff]{2,}", text or "")
    stopwords = {
        "this",
        "that",
        "with",
        "from",
        "using",
        "based",
        "between",
        "through",
        "their",
        "paper",
        "study",
        "results",
        "method",
        "model",
        "研究",
        "方法",
        "论文",
        "结果",
        "通过",
        "基于",
        "一种",
    }
    seen: set[str] = set()
    keywords: list[str] = []
    for token in tokens:
        normalized = token.lower()
        if normalized in stopwords or normalized in seen:
            continue
        seen.add(normalized)
        keywords.append(token)
        if len(keywords) >= max_terms:
            break
    return keywords


def _abstract_from_inverted_index(index: dict[str, list[int]] | None) -> str:
    if not isinstance(index, dict):
        return ""
    words: list[tuple[int, str]] = []
    for word, positions in index.items():
        if not isinstance(positions, list):
            continue
        for position in positions:
            if isinstance(position, int):
                words.append((position, word))
    return " ".join(word for _, word in sorted(words))[:1200]


def _compact_query(query: str) -> str:
    return re.sub(r"\s+", " ", _clean_text(query)).strip()[:420]


def _clean_text(value: str) -> str:
    text = re.sub(r"<[^>]+>", " ", str(value or ""))
    return re.sub(r"\s+", " ", text).strip()


def _fallback_articles(query: str, *, context_title: str, limit: int) -> list[LiteratureArticle]:
    seed = context_title or query or "Research topic"
    year = datetime.now(timezone.utc).year
    templates = [
        "Recent advances in {seed}",
        "A survey of emerging methods for {seed}",
        "Benchmarking evidence around {seed}",
        "Open challenges and future directions in {seed}",
        "Integrative perspectives on {seed}",
    ]
    return [
        LiteratureArticle(
            title=template.format(seed=seed)[:220],
            authors=["Research Safari Scout"],
            venue="Fallback Literature Scout",
            publication_year=year,
            publication_date=f"{year}-01-01",
            url="https://openalex.org",
            source="fallback",
            relevance_note="本地占位推荐：真实 web search 未成功，请检查网络或稍后重试。",
        )
        for template in templates[:limit]
    ]


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _user_agent(email: str = "") -> str:
    if email:
        return f"ResearchSafari/0.1 (mailto:{email})"
    return "ResearchSafari/0.1"
