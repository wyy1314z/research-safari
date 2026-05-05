from __future__ import annotations

import json
from typing import Any

from pydantic import ValidationError

from . import repositories as repo
from .config import settings
from .llm import MockLLMProvider, get_llm_provider
from .models import (
    AgentRun,
    CreatureExtractorOutput,
    FusionAlchemistOutput,
    FusionRecipeRequest,
    FusionRunResponse,
    HabitatBuildResponse,
    PaperHabitat,
    SkepticAgentOutput,
)
from .prompts import PROMPT_IDS, load_prompt


MAX_LLM_TEXT_CHARS = 30000


def build_paper_habitat(
    conn,
    *,
    paper_id: str,
    user_id: str,
    force: bool = False,
) -> HabitatBuildResponse:
    paper = repo.get_paper(conn, paper_id, user_id=user_id)
    if not paper:
        raise KeyError(f"Paper not found: {paper_id}")

    cached_habitat = repo.get_habitat_by_paper(conn, paper_id, user_id=user_id)
    if cached_habitat and not force and not _should_rebuild_cached_habitat(conn, cached_habitat):
        return HabitatBuildResponse(
            habitat=cached_habitat,
            llm_trace_id=None,
            provider="cache",
        )

    prompt_name = "creature_extractor"
    prompt_id = PROMPT_IDS[prompt_name]
    system_prompt = load_prompt(prompt_name)
    provider = get_llm_provider()
    input_payload = {
        "paper": {
            "id": paper.id,
            "title": paper.title,
            "abstract": paper.abstract,
            "raw_text": _limit_text_for_llm(paper.raw_text),
        },
        "user_context": {
            "research_interests": [],
            "preferred_language": "zh-CN",
        },
    }
    messages = [
        {"role": "system", "content": system_prompt},
        {
            "role": "user",
            "content": json.dumps(input_payload, ensure_ascii=False),
        },
    ]

    try:
        result = provider.generate_json(prompt_id=prompt_id, messages=messages)
        parsed = _normalize_extractor_output(result.data, paper_id=paper.id)
        trace_id = repo.create_llm_trace(
            conn,
            prompt_id=prompt_id,
            provider=result.provider,
            model=result.model,
            status="success",
            input_json=input_payload,
            output_json=result.data,
            latency_ms=result.latency_ms,
            user_id=user_id,
        )
    except Exception as exc:
        error_trace_id = repo.create_llm_trace(
            conn,
            prompt_id=prompt_id,
            provider=getattr(provider, "provider_name", "unknown"),
            model=getattr(provider, "model_name", "unknown"),
            status="error",
            input_json=input_payload,
            error=str(exc),
            user_id=user_id,
        )
        if settings.llm_fallback_to_mock and getattr(provider, "provider_name", "") != "mock":
            result, parsed, trace_id = _run_habitat_mock_fallback(
                conn,
                prompt_id=prompt_id,
                messages=messages,
                input_payload=input_payload,
                paper_id=paper.id,
                user_id=user_id,
                error_trace_id=error_trace_id,
                original_error=exc,
            )
        else:
            # Preserve the diagnostic trace before FastAPI converts the failure to 502.
            conn.commit()
            raise RuntimeError(f"Habitat LLM call failed; trace_id={error_trace_id}; error={exc}") from exc

    habitat_id, created_at = repo.upsert_habitat(
        conn,
        paper_id=paper.id,
        summary=parsed.paper_habitat_summary,
        hidden_quests=parsed.hidden_quests,
        raw_output=_annotate_habitat_raw_output(result.data, provider=result.provider, model=result.model),
    )
    creatures = [
        repo.create_creature_candidate(
            conn,
            paper_id=paper.id,
            habitat_id=habitat_id,
            candidate=candidate,
        )
        for candidate in parsed.creatures
    ]
    habitat = PaperHabitat(
        id=habitat_id,
        paper_id=paper.id,
        summary=parsed.paper_habitat_summary,
        hidden_quests=parsed.hidden_quests,
        creatures=creatures,
        created_at=created_at,
    )
    return HabitatBuildResponse(
        habitat=habitat,
        llm_trace_id=trace_id,
        provider=result.provider,
    )


def _should_rebuild_cached_habitat(conn, habitat: PaperHabitat) -> bool:
    if settings.llm_provider == "mock" or not settings.has_openai_credentials:
        return False
    raw_output = repo.get_habitat_raw_output(conn, habitat.paper_id)
    provider = raw_output.get("_research_safari_provider")
    return provider == "mock" or _looks_like_mock_habitat(habitat.summary, habitat.hidden_quests)


def _looks_like_mock_habitat(summary: str, hidden_quests: list[str]) -> bool:
    joined = " ".join([summary, *hidden_quests])
    markers = [
        "演示栖息地",
        "请配置 API key",
        "配置 OPENAI_API_KEY",
        "mock fallback",
        "本地占位结果",
    ]
    return any(marker in joined for marker in markers)


def _annotate_habitat_raw_output(data: dict[str, Any], *, provider: str, model: str) -> dict[str, Any]:
    return {
        **data,
        "_research_safari_provider": provider,
        "_research_safari_model": model,
    }


def _run_habitat_mock_fallback(
    conn,
    *,
    prompt_id: str,
    messages: list[dict[str, str]],
    input_payload: dict[str, Any],
    paper_id: str,
    user_id: str,
    error_trace_id: str,
    original_error: Exception,
) -> tuple[Any, CreatureExtractorOutput, str]:
    provider = MockLLMProvider()
    try:
        result = provider.generate_json(prompt_id=prompt_id, messages=messages)
        result.data = _mark_mock_fallback_output(result.data, error_trace_id=error_trace_id)
        parsed = _normalize_extractor_output(result.data, paper_id=paper_id)
    except Exception as fallback_exc:
        conn.commit()
        raise RuntimeError(
            f"Habitat LLM call failed; trace_id={error_trace_id}; "
            f"mock fallback also failed: {fallback_exc}"
        ) from fallback_exc

    trace_id = repo.create_llm_trace(
        conn,
        prompt_id=prompt_id,
        provider=result.provider,
        model=result.model,
        status="fallback_success",
        input_json={
            **input_payload,
            "fallback_from_trace_id": error_trace_id,
            "fallback_error": str(original_error)[:2000],
        },
        output_json=result.data,
        latency_ms=result.latency_ms,
        user_id=user_id,
    )
    return result, parsed, trace_id


def _mark_mock_fallback_output(data: dict[str, Any], *, error_trace_id: str) -> dict[str, Any]:
    hidden_quests = [
        f"真实 LLM 抽取失败，已临时使用本地占位结果。请查看 llm_traces：{error_trace_id}",
        "确认 OPENAI_API_KEY、OPENAI_BASE_URL、RESEARCH_SAFARI_MODEL 是否与当前 uvicorn 进程一致，然后勾选“重新调用模型”。",
    ]
    hidden_quests.extend(data.get("hidden_quests", []))
    return {
        **data,
        "paper_habitat_summary": (
            "真实 LLM 抽取失败，以下是本地 mock fallback 生成的占位 Paper Habitat，"
            "不应作为正式科研抽取结果。"
        ),
        "hidden_quests": hidden_quests,
    }


def _normalize_extractor_output(data: dict[str, Any], *, paper_id: str) -> CreatureExtractorOutput:
    data = _coerce_creature_extractor_data(data)
    try:
        parsed = CreatureExtractorOutput(**data)
    except ValidationError as exc:
        raise ValueError(f"Creature extractor output failed validation: {exc}") from exc

    for creature in parsed.creatures:
        for span in creature.source_spans:
            if not span.paper_id:
                span.paper_id = paper_id
    return parsed


def _coerce_creature_extractor_data(data: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(data, dict):
        return data
    normalized = dict(data)
    normalized["paper_habitat_summary"] = str(normalized.get("paper_habitat_summary", "")).strip()
    normalized["hidden_quests"] = _coerce_string_list(normalized.get("hidden_quests", []))

    creatures = normalized.get("creatures", [])
    if not isinstance(creatures, list):
        creatures = []
    normalized["creatures"] = [
        _coerce_creature_candidate(raw)
        for raw in creatures
        if isinstance(raw, dict)
    ]
    return normalized


def _coerce_creature_candidate(raw: dict[str, Any]) -> dict[str, Any]:
    creature = dict(raw)
    creature["name"] = str(creature.get("name", "未命名 Creature")).strip() or "未命名 Creature"
    creature["type"] = _coerce_creature_type(creature.get("type"))
    creature["summary"] = str(creature.get("summary", "")).strip()
    creature["disciplines"] = _coerce_string_list(creature.get("disciplines", []))
    creature["source_spans"] = _coerce_source_spans(creature.get("source_spans", []))
    creature["rarity"] = _coerce_rarity(creature.get("rarity"))
    creature["evidence_level"] = _coerce_int(creature.get("evidence_level", 1), default=1, minimum=0, maximum=5)
    creature["mastery_level"] = _coerce_int(creature.get("mastery_level", 0), default=0, minimum=0, maximum=5)
    creature["skills"] = _coerce_string_list(creature.get("skills", []))
    creature["weaknesses"] = _coerce_string_list(creature.get("weaknesses", []))
    creature["capture_question"] = str(creature.get("capture_question", "")).strip()
    return creature


def _coerce_creature_type(value: Any) -> str:
    key = str(value or "").strip().lower()
    mapping = {
        "concept": "concept",
        "概念": "concept",
        "idea": "concept",
        "finding": "concept",
        "phenomenon": "concept",
        "method": "method",
        "methods": "method",
        "方法": "method",
        "approach": "method",
        "technique": "method",
        "tool": "method",
        "mechanism": "mechanism",
        "机制": "mechanism",
        "process": "mechanism",
        "dataset": "dataset",
        "data": "dataset",
        "数据": "dataset",
        "数据集": "dataset",
        "benchmark": "dataset",
        "metric": "metric",
        "指标": "metric",
        "measure": "metric",
        "property": "metric",
        "attribute": "metric",
        "limitation": "limitation",
        "limitations": "limitation",
        "局限": "limitation",
        "限制": "limitation",
        "challenge": "limitation",
        "risk": "limitation",
    }
    return mapping.get(key, "concept")


def _coerce_rarity(value: Any) -> str:
    key = str(value or "").strip().lower()
    mapping = {
        "common": "common",
        "常见": "common",
        "普通": "common",
        "一般": "common",
        "uncommon": "uncommon",
        "不常见": "uncommon",
        "较少见": "uncommon",
        "rare": "rare",
        "稀有": "rare",
        "罕见": "rare",
        "legendary": "legendary",
        "传奇": "legendary",
        "极稀有": "legendary",
    }
    return mapping.get(key, "common")


def _coerce_string_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        parts = [part.strip() for part in value.replace("；", ";").replace("，", ",").split(",")]
        return [part for chunk in parts for part in chunk.split(";") if part.strip()]
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    return [str(value).strip()] if str(value).strip() else []


def _coerce_source_spans(value: Any) -> list[dict[str, str]]:
    if value is None:
        return []
    if isinstance(value, str):
        return [{"section": "", "text": value.strip()}] if value.strip() else []
    if not isinstance(value, list):
        return []
    spans: list[dict[str, str]] = []
    for item in value:
        if isinstance(item, str):
            if item.strip():
                spans.append({"section": "", "text": item.strip()})
            continue
        if isinstance(item, dict):
            spans.append(
                {
                    "paper_id": str(item.get("paper_id", "")).strip() or None,
                    "section": str(item.get("section", "")).strip(),
                    "text": str(item.get("text", "")).strip(),
                }
            )
    return spans


def _coerce_int(value: Any, *, default: int, minimum: int, maximum: int) -> int:
    try:
        number = int(float(value))
    except (TypeError, ValueError):
        number = default
    return max(minimum, min(maximum, number))


def _limit_text_for_llm(text: str) -> str:
    if len(text) <= MAX_LLM_TEXT_CHARS:
        return text
    head = text[: int(MAX_LLM_TEXT_CHARS * 0.72)]
    tail = text[-int(MAX_LLM_TEXT_CHARS * 0.28) :]
    return f"{head}\n\n[... PDF text truncated for LLM context ...]\n\n{tail}"


def run_fusion_recipe(conn, *, payload: FusionRecipeRequest, user_id: str) -> FusionRunResponse:
    creatures = repo.get_creatures_by_ids(conn, payload.creature_ids, user_id=user_id)
    if len(creatures) != len(payload.creature_ids):
        found = {creature.id for creature in creatures}
        missing = [creature_id for creature_id in payload.creature_ids if creature_id not in found]
        raise KeyError(f"Creature not found: {', '.join(missing)}")
    captured = [creature for creature in creatures if creature.status == "captured"]
    if len(captured) < 2:
        raise ValueError("At least two captured creatures are required for fusion")

    provider = get_llm_provider()
    curator_output = _run_curator_agent(creatures, mode=payload.mode)
    evidence_output = _run_evidence_scout_agent(creatures)
    prompt_name = "fusion_alchemist"
    prompt_id = PROMPT_IDS[prompt_name]
    input_payload = {
        "selected_creatures": [creature.model_dump() for creature in creatures],
        "fusion_mode": payload.mode,
        "user_profile": {},
        "curator_brief": curator_output,
        "retrieved_evidence": evidence_output["supporting_evidence"],
        "retrieved_counter_evidence": evidence_output["counter_evidence"],
    }
    messages = [
        {"role": "system", "content": load_prompt(prompt_name)},
        {"role": "user", "content": json.dumps(input_payload, ensure_ascii=False)},
    ]

    trace_ids: list[str] = []
    try:
        result = provider.generate_json(prompt_id=prompt_id, messages=messages)
        parsed = _normalize_fusion_output(result.data)
        trace_ids.append(
            repo.create_llm_trace(
                conn,
                prompt_id=prompt_id,
                provider=result.provider,
                model=result.model,
                status="success",
                input_json=input_payload,
                output_json=result.data,
                latency_ms=result.latency_ms,
                user_id=user_id,
            )
        )
    except Exception as exc:
        trace_ids.append(
            repo.create_llm_trace(
                conn,
                prompt_id=prompt_id,
                provider=getattr(provider, "provider_name", "unknown"),
                model=getattr(provider, "model_name", "unknown"),
                status="error",
                input_json=input_payload,
                error=str(exc),
                user_id=user_id,
            )
        )
        raise

    recipe_id = repo.create_fusion_recipe(
        conn,
        payload=payload,
        raw_output={
            "multi_agent_workspace": {
                "curator": curator_output,
                "evidence_scout": evidence_output,
                "fusion_alchemist": result.data,
            }
        },
        user_id=user_id,
    )
    agent_runs: list[AgentRun] = [
        repo.create_agent_run(
            conn,
            recipe_id=recipe_id,
            agent_name="Curator Agent",
            role="整理 Creature 队伍、识别互补性与融合风险。",
            input_summary=f"{len(creatures)} captured creatures, mode={payload.mode}",
            output_summary=curator_output["brief"],
            output_json=curator_output,
        ),
        repo.create_agent_run(
            conn,
            recipe_id=recipe_id,
            agent_name="Evidence Scout",
            role="从 Creature 的 source spans 中抽取支持线索和证据缺口。",
            input_summary="source_spans from selected creatures",
            output_summary=evidence_output["brief"],
            output_json=evidence_output,
        ),
        repo.create_agent_run(
            conn,
            recipe_id=recipe_id,
            agent_name="Fusion Alchemist",
            role="基于 Curator brief 和证据线索生成候选科研假设。",
            input_summary=f"mode={payload.mode}; creatures={', '.join(c.name for c in creatures)}",
            output_summary=f"生成 {len(parsed.hypotheses)} 个候选假设。",
            output_json=result.data,
            llm_trace_id=trace_ids[-1] if trace_ids else None,
        ),
    ]
    hypotheses = []
    skeptic_outputs: list[dict[str, Any]] = []
    for draft in parsed.hypotheses[:3]:
        skeptic, skeptic_trace_id = _run_skeptic(conn, provider=provider, draft=draft, user_id=user_id)
        if skeptic_trace_id:
            trace_ids.append(skeptic_trace_id)
        skeptic_outputs.append(
            {
                "hypothesis_title": draft.title,
                "overall_judgment": skeptic.overall_judgment,
                "scores": skeptic.scores,
                "weak_links": skeptic.weak_links,
                "missing_evidence": skeptic.missing_evidence,
                "trace_id": skeptic_trace_id,
            }
        )
        hypotheses.append(
            repo.create_hypothesis(
                conn,
                recipe_id=recipe_id,
                creature_ids=payload.creature_ids,
                draft=draft,
                skeptic=skeptic,
            )
        )

    agent_runs.append(
        repo.create_agent_run(
            conn,
            recipe_id=recipe_id,
            agent_name="Skeptic Agent",
            role="逐条审查候选假设，寻找薄弱环节、过度声称和关键实验。",
            input_summary=f"{len(hypotheses)} hypotheses",
            output_summary=f"完成 {len(skeptic_outputs)} 轮批判审查。",
            output_json={"critiques": skeptic_outputs},
            llm_trace_id=trace_ids[-1] if trace_ids else None,
        )
    )
    quest_master_output = _run_quest_master_agent(hypotheses)
    agent_runs.append(
        repo.create_agent_run(
            conn,
            recipe_id=recipe_id,
            agent_name="Quest Master",
            role="把融合结果转化为后续阅读、证据和实验任务路线。",
            input_summary=f"{len(hypotheses)} hypotheses with skeptic critiques",
            output_summary=quest_master_output["brief"],
            output_json=quest_master_output,
        )
    )

    return FusionRunResponse(
        recipe_id=recipe_id,
        hypotheses=hypotheses,
        llm_trace_ids=trace_ids,
        agent_runs=agent_runs,
        provider=getattr(provider, "provider_name", "unknown"),
    )


def _run_curator_agent(creatures, *, mode: str) -> dict[str, Any]:
    types = sorted({creature.type for creature in creatures})
    disciplines = sorted({discipline for creature in creatures for discipline in creature.disciplines})
    names = [creature.name for creature in creatures]
    rare = [creature.name for creature in creatures if creature.rarity in {"rare", "legendary"}]
    risks = []
    if len(types) == 1:
        risks.append("队伍类型较单一，融合可能更像同类概念扩展而非跨机制组合。")
    if not rare:
        risks.append("缺少 rare/legendary Creature，假设新颖性可能偏保守。")
    if any(creature.evidence_level <= 1 for creature in creatures):
        risks.append("部分 Creature 证据等级较低，生成假设需要标注不确定性。")
    bridge_candidates = [
        f"{left.name} × {right.name}"
        for index, left in enumerate(creatures)
        for right in creatures[index + 1 :]
        if left.type != right.type or set(left.disciplines) != set(right.disciplines)
    ][:5]
    return {
        "brief": f"Curator 组建了 {len(creatures)} 个 Creature 的融合队伍，覆盖 {', '.join(types) or 'unknown'}。",
        "mode": mode,
        "creature_names": names,
        "type_coverage": types,
        "discipline_coverage": disciplines[:10],
        "rare_assets": rare,
        "bridge_candidates": bridge_candidates,
        "risks": risks or ["队伍结构可用于生成跨概念假设。"],
    }


def _run_evidence_scout_agent(creatures) -> dict[str, Any]:
    supporting = []
    gaps = []
    for creature in creatures:
        spans = [span.text for span in creature.source_spans if span.text.strip()]
        if spans:
            supporting.append(
                {
                    "creature": creature.name,
                    "section": creature.source_spans[0].section,
                    "evidence": spans[0][:320],
                }
            )
        else:
            gaps.append(f"{creature.name} 缺少 source span，需要回到原文补证据。")
    counter = [
        {
            "risk": "当前证据多来自输入论文或 Creature 摘要，尚未引入外部反例检索。",
            "recommended_agent": "Counter Evidence Agent",
        }
    ]
    return {
        "brief": f"Evidence Scout 整理了 {len(supporting)} 条支持线索和 {len(gaps)} 个证据缺口。",
        "supporting_evidence": supporting,
        "counter_evidence": counter,
        "evidence_gaps": gaps,
    }


def _run_quest_master_agent(hypotheses) -> dict[str, Any]:
    quests = []
    for hypothesis in hypotheses:
        quests.extend(
            {
                "hypothesis": hypothesis.title,
                "title": quest.title,
                "type": quest.type,
                "description": quest.description,
            }
            for quest in hypothesis.quests
        )
    priority = sorted(quests, key=lambda quest: {"evidence": 0, "experiment": 1, "method": 2}.get(quest["type"], 3))[:6]
    return {
        "brief": f"Quest Master 汇总了 {len(quests)} 个后续任务，并挑选 {len(priority)} 个优先任务。",
        "priority_quests": priority,
        "next_team": ["Evidence Scout", "Counter Evidence Agent", "Method Designer"],
    }


def _normalize_fusion_output(data: dict[str, Any]) -> FusionAlchemistOutput:
    try:
        parsed = FusionAlchemistOutput(**data)
    except ValidationError as exc:
        raise ValueError(f"Fusion alchemist output failed validation: {exc}") from exc
    if not parsed.hypotheses:
        raise ValueError("Fusion alchemist returned no hypotheses")
    return parsed


def _run_skeptic(conn, *, provider, draft, user_id: str) -> tuple[SkepticAgentOutput, str | None]:
    prompt_name = "skeptic_agent"
    prompt_id = PROMPT_IDS[prompt_name]
    input_payload = {
        "hypothesis": draft.model_dump(),
        "available_evidence": draft.supporting_evidence,
        "counter_evidence": draft.counter_evidence,
    }
    messages = [
        {"role": "system", "content": load_prompt(prompt_name)},
        {"role": "user", "content": json.dumps(input_payload, ensure_ascii=False)},
    ]
    try:
        result = provider.generate_json(prompt_id=prompt_id, messages=messages)
        parsed = SkepticAgentOutput(**result.data)
        trace_id = repo.create_llm_trace(
            conn,
            prompt_id=prompt_id,
            provider=result.provider,
            model=result.model,
            status="success",
            input_json=input_payload,
            output_json=result.data,
            latency_ms=result.latency_ms,
            user_id=user_id,
        )
        return parsed, trace_id
    except Exception as exc:
        trace_id = repo.create_llm_trace(
            conn,
            prompt_id=prompt_id,
            provider=getattr(provider, "provider_name", "unknown"),
            model=getattr(provider, "model_name", "unknown"),
            status="error",
            input_json=input_payload,
            error=str(exc),
            user_id=user_id,
        )
        fallback = SkepticAgentOutput(
            overall_judgment="critique_failed",
            scores={
                "novelty": 0.0,
                "testability": 0.0,
                "mechanistic_clarity": 0.0,
                "evidence_strength": 0.0,
                "risk": 1.0,
            },
            weak_links=[f"Skeptic Agent failed: {exc}"],
            missing_evidence=["需要重新运行审查。"],
        )
        return fallback, trace_id
