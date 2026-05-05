from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from sqlite3 import Connection, Row
from typing import Any

from .models import (
    AgentRun,
    Creature,
    CreatureCandidate,
    CreatureCaptureRequest,
    EcoPoolCreature,
    EcoPoolFacet,
    EcoPoolResponse,
    FusionHypothesisDraft,
    FusionRecipeRequest,
    Hypothesis,
    MechanismStep,
    Paper,
    PaperCreate,
    PaperHabitat,
    Quest,
    SkepticAgentOutput,
    SkepticCritique,
    SourceSpan,
)
from .taxonomy import classify_creature

CREATURE_TYPE_TOPICS = {
    "concept": "概念",
    "method": "方法",
    "mechanism": "机制",
    "dataset": "数据集",
    "metric": "指标",
    "limitation": "局限",
}

CONTROLLED_CREATURE_TOPIC_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("空间组织", ("空间组织", "空间分布", "空间关系", "空间特征", "spatial", "neighborhood")),
    ("空间免疫生态", ("空间免疫", "免疫生态位", "免疫邻域", "细胞邻域", "cellular neighborhood")),
    ("肿瘤微环境", ("肿瘤微环境", "肿瘤-免疫", "tumor microenvironment", "tme")),
    ("免疫治疗预测", ("免疫治疗", "治疗反应", "治疗应答", "应答预测", "immunotherapy", "therapy response")),
    ("图结构建模", ("图特征", "图结构", "图论", "graph-based", "graph feature", "network")),
    ("预测模型", ("预测模型", "预测性", "预测因子", "response prediction", "prediction model")),
    ("临床分层", ("患者分层", "临床分层", "精准医疗", "patient stratification")),
    ("生物标志物", ("生物标志物", "biomarker", "pd-l1", "pdl1")),
    ("研究构思评估", ("研究构思", "idea generation", "research idea", "盲审", "专家评估", "评分标准")),
    ("新颖性-可行性权衡", ("新颖性", "可行性", "novelty", "feasibility")),
    ("想法多样性", ("多样性", "同质化", "重复", "diversity")),
    ("LLM研究代理", ("llm", "大语言模型", "研究代理", "research agent")),
    ("自动化执行验证", ("自动化", "执行代理", "可执行代码", "自动执行", "validation")),
    ("机制链", ("机制链", "因果链", "机制假说", "因果机制")),
    ("问题拆解", ("核心研究问题", "问题拆解", "研究问题")),
    ("人工智能评估", ("人工智能评估", "ai评估", "模型评估", "capability evaluation")),
    ("自然语言处理", ("自然语言处理", "nlp")),
    ("局限与风险", ("局限", "陷阱", "风险", "失败信号", "过度声称", "limitation")),
]


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:16]}"


def _json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def _json_loads(value: str | None, default: Any) -> Any:
    if not value:
        return default
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return default


def row_to_paper(row: Row) -> Paper:
    return Paper(
        id=row["id"],
        title=row["title"],
        abstract=row["abstract"],
        raw_text=row["raw_text"],
        created_at=row["created_at"],
    )


def row_to_creature(row: Row) -> Creature:
    source_spans = [
        SourceSpan(**span) if isinstance(span, dict) else SourceSpan(text=str(span))
        for span in _json_loads(row["source_spans_json"], [])
    ]
    return Creature(
        id=row["id"],
        paper_id=row["paper_id"],
        habitat_id=row["habitat_id"],
        name=row["name"],
        type=row["type"],
        summary=row["summary"],
        disciplines=_json_loads(row["disciplines_json"], []),
        source_spans=source_spans,
        rarity=row["rarity"],
        evidence_level=row["evidence_level"],
        mastery_level=row["mastery_level"],
        skills=_json_loads(row["skills_json"], []),
        weaknesses=_json_loads(row["weaknesses_json"], []),
        capture_question=row["capture_question"],
        status=row["status"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def create_paper(conn: Connection, payload: PaperCreate, *, user_id: str) -> Paper:
    paper = Paper(
        id=new_id("paper"),
        title=payload.title.strip(),
        abstract=payload.abstract.strip(),
        raw_text=payload.raw_text.strip(),
        created_at=now_iso(),
    )
    conn.execute(
        """
        INSERT INTO papers (id, user_id, title, abstract, raw_text, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (paper.id, user_id, paper.title, paper.abstract, paper.raw_text, paper.created_at),
    )
    return paper


def get_paper(conn: Connection, paper_id: str, *, user_id: str | None = None) -> Paper | None:
    if user_id:
        row = conn.execute("SELECT * FROM papers WHERE id = ? AND user_id = ?", (paper_id, user_id)).fetchone()
    else:
        row = conn.execute("SELECT * FROM papers WHERE id = ?", (paper_id,)).fetchone()
    return row_to_paper(row) if row else None


def update_paper_content(
    conn: Connection,
    *,
    paper_id: str,
    title: str,
    abstract: str,
    raw_text: str,
) -> Paper | None:
    conn.execute(
        """
        UPDATE papers
        SET title = ?, abstract = ?, raw_text = ?
        WHERE id = ?
        """,
        (title.strip(), abstract.strip(), raw_text.strip(), paper_id),
    )
    return get_paper(conn, paper_id)


def list_papers(conn: Connection, *, user_id: str) -> list[Paper]:
    rows = conn.execute(
        "SELECT * FROM papers WHERE user_id = ? ORDER BY created_at DESC",
        (user_id,),
    ).fetchall()
    return [row_to_paper(row) for row in rows]


def upsert_habitat(
    conn: Connection,
    *,
    paper_id: str,
    summary: str,
    hidden_quests: list[str],
    raw_output: dict[str, Any],
) -> tuple[str, str]:
    existing = conn.execute(
        "SELECT id, created_at FROM paper_habitats WHERE paper_id = ?",
        (paper_id,),
    ).fetchone()
    if existing:
        habitat_id = existing["id"]
        created_at = existing["created_at"]
        conn.execute(
            """
            UPDATE paper_habitats
            SET summary = ?, hidden_quests_json = ?, raw_output_json = ?
            WHERE id = ?
            """,
            (summary, _json_dumps(hidden_quests), _json_dumps(raw_output), habitat_id),
        )
        conn.execute(
            "DELETE FROM creatures WHERE paper_id = ? AND status = 'candidate'",
            (paper_id,),
        )
        return habitat_id, created_at

    habitat_id = new_id("habitat")
    created_at = now_iso()
    conn.execute(
        """
        INSERT INTO paper_habitats
            (id, paper_id, summary, hidden_quests_json, raw_output_json, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (habitat_id, paper_id, summary, _json_dumps(hidden_quests), _json_dumps(raw_output), created_at),
    )
    return habitat_id, created_at


def create_creature_candidate(
    conn: Connection,
    *,
    paper_id: str,
    habitat_id: str,
    candidate: CreatureCandidate,
) -> Creature:
    created_at = now_iso()
    creature = Creature(
        id=new_id("creature"),
        paper_id=paper_id,
        habitat_id=habitat_id,
        name=candidate.name.strip(),
        type=candidate.type,
        summary=candidate.summary.strip(),
        disciplines=candidate.disciplines,
        source_spans=candidate.source_spans,
        rarity=candidate.rarity,
        evidence_level=candidate.evidence_level,
        mastery_level=candidate.mastery_level,
        skills=candidate.skills,
        weaknesses=candidate.weaknesses,
        capture_question=candidate.capture_question,
        status="candidate",
        created_at=created_at,
        updated_at=created_at,
    )
    conn.execute(
        """
        INSERT INTO creatures
            (id, paper_id, habitat_id, name, type, summary, disciplines_json,
             source_spans_json, rarity, evidence_level, mastery_level, skills_json,
             weaknesses_json, capture_question, status, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            creature.id,
            creature.paper_id,
            creature.habitat_id,
            creature.name,
            creature.type,
            creature.summary,
            _json_dumps(creature.disciplines),
            _json_dumps([span.model_dump() for span in creature.source_spans]),
            creature.rarity,
            creature.evidence_level,
            creature.mastery_level,
            _json_dumps(creature.skills),
            _json_dumps(creature.weaknesses),
            creature.capture_question,
            creature.status,
            creature.created_at,
            creature.updated_at,
        ),
    )
    return creature


def get_habitat_by_paper(conn: Connection, paper_id: str, *, user_id: str | None = None) -> PaperHabitat | None:
    if user_id and not get_paper(conn, paper_id, user_id=user_id):
        return None
    row = conn.execute("SELECT * FROM paper_habitats WHERE paper_id = ?", (paper_id,)).fetchone()
    if not row:
        return None
    creatures = list_creatures(conn, paper_id=paper_id, user_id=user_id)
    return PaperHabitat(
        id=row["id"],
        paper_id=row["paper_id"],
        summary=row["summary"],
        hidden_quests=_json_loads(row["hidden_quests_json"], []),
        creatures=creatures,
        created_at=row["created_at"],
    )


def get_habitat_raw_output(conn: Connection, paper_id: str) -> dict[str, Any]:
    row = conn.execute(
        "SELECT raw_output_json FROM paper_habitats WHERE paper_id = ?",
        (paper_id,),
    ).fetchone()
    return _json_loads(row["raw_output_json"], {}) if row else {}


def list_creatures(
    conn: Connection,
    *,
    paper_id: str | None = None,
    status: str | None = None,
    user_id: str | None = None,
) -> list[Creature]:
    clauses: list[str] = []
    params: list[str] = []
    join = ""
    if user_id:
        join = "JOIN papers p ON p.id = creatures.paper_id"
        clauses.append("p.user_id = ?")
        params.append(user_id)
    if paper_id:
        clauses.append("creatures.paper_id = ?")
        params.append(paper_id)
    if status:
        clauses.append("creatures.status = ?")
        params.append(status)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = conn.execute(
        f"SELECT creatures.* FROM creatures {join} {where} ORDER BY creatures.created_at DESC",
        params,
    ).fetchall()
    return [row_to_creature(row) for row in rows]


def get_ecopool(
    conn: Connection,
    *,
    research_domain: str | None = None,
    creature_role: str | None = None,
    topic_cluster: str | None = None,
    discipline_topic: str | None = None,
    paper_topic: str | None = None,
    creature_topic: str | None = None,
    q: str | None = None,
    user_id: str | None = None,
) -> EcoPoolResponse:
    user_clause = "AND p.user_id = ?" if user_id else ""
    params = [user_id] if user_id else []
    rows = conn.execute(
        f"""
        SELECT
            c.*,
            p.title AS paper_title,
            p.abstract AS paper_abstract
        FROM creatures c
        JOIN papers p ON p.id = c.paper_id
        WHERE c.status = 'captured'
        {user_clause}
        ORDER BY c.updated_at DESC
        """,
        params,
    ).fetchall()

    entries: list[EcoPoolCreature] = []
    for row in rows:
        creature = row_to_creature(row)
        taxonomy = classify_creature(
            creature,
            paper_title=row["paper_title"],
            paper_abstract=row["paper_abstract"],
        )
        entry = EcoPoolCreature(
            creature=creature,
            paper_title=row["paper_title"],
            paper_topic=_paper_topic(row["paper_title"], row["paper_abstract"]),
            discipline_topics=_discipline_topics(creature),
            creature_topics=_creature_topics(creature),
            research_domains=taxonomy["research_domains"],
            creature_roles=taxonomy["creature_roles"],
            topic_clusters=taxonomy["topic_clusters"],
        )
        if _matches_ecopool_filters(
            entry,
            research_domain=research_domain,
            creature_role=creature_role,
            topic_cluster=topic_cluster,
            discipline_topic=discipline_topic,
            paper_topic=paper_topic,
            creature_topic=creature_topic,
            q=q,
        ):
            entries.append(entry)

    return EcoPoolResponse(
        creatures=entries,
        research_domains=_facet_counts(topic for entry in entries for topic in entry.research_domains),
        creature_roles=_facet_counts(topic for entry in entries for topic in entry.creature_roles),
        topic_clusters=_facet_counts(topic for entry in entries for topic in entry.topic_clusters),
        discipline_topics=_facet_counts(topic for entry in entries for topic in entry.discipline_topics),
        paper_topics=_facet_counts(entry.paper_topic for entry in entries),
        creature_topics=_facet_counts(topic for entry in entries for topic in entry.creature_topics),
    )


def get_creature(conn: Connection, creature_id: str) -> Creature | None:
    row = conn.execute("SELECT * FROM creatures WHERE id = ?", (creature_id,)).fetchone()
    return row_to_creature(row) if row else None


def _paper_topic(title: str, abstract: str) -> str:
    title = (title or "").strip()
    if title:
        return title[:120]
    abstract = (abstract or "").strip()
    return abstract[:80] if abstract else "未命名文章主题"


def _discipline_topics(creature: Creature) -> list[str]:
    topics = [topic.strip() for topic in creature.disciplines if topic.strip()]
    return _unique(topics) or ["未标注学科"]


def _creature_topics(creature: Creature) -> list[str]:
    text = _creature_topic_text(creature)
    topics: list[str] = [CREATURE_TYPE_TOPICS.get(creature.type, creature.type)]
    topics.extend(label for label, keywords in CONTROLLED_CREATURE_TOPIC_RULES if _contains_any(text, keywords))

    # If no rule fired, keep one compact entity-like fallback instead of regex-sliced fragments.
    if len(topics) == 1:
        fallback = _safe_creature_name_topic(creature.name)
        if fallback:
            topics.append(fallback)

    return _unique(topic for topic in topics if topic)[:6]


def _creature_topic_text(creature: Creature) -> str:
    parts = [
        creature.name,
        creature.summary,
        creature.capture_question,
        " ".join(creature.skills),
        " ".join(creature.weaknesses),
        " ".join(creature.disciplines),
    ]
    return " ".join(part for part in parts if part).lower()


def _contains_any(text: str, keywords: tuple[str, ...]) -> bool:
    return any(keyword.lower() in text for keyword in keywords)


def _safe_creature_name_topic(name: str) -> str | None:
    label = (name or "").strip()
    if not 2 <= len(label) <= 16:
        return None
    if re.search(r"[，。；：！？、,.!?;:()\[\]{}（）【】“”\"'‘’]", label):
        return None
    if label.lower() in CREATURE_TYPE_TOPICS or label in CREATURE_TYPE_TOPICS.values():
        return None
    return label


def _matches_ecopool_filters(
    entry: EcoPoolCreature,
    *,
    research_domain: str | None,
    creature_role: str | None,
    topic_cluster: str | None,
    discipline_topic: str | None,
    paper_topic: str | None,
    creature_topic: str | None,
    q: str | None,
) -> bool:
    if research_domain and research_domain not in entry.research_domains:
        return False
    if creature_role and creature_role not in entry.creature_roles:
        return False
    if topic_cluster and topic_cluster not in entry.topic_clusters:
        return False
    if discipline_topic and discipline_topic not in entry.discipline_topics:
        return False
    if paper_topic and paper_topic != entry.paper_topic:
        return False
    if creature_topic and creature_topic not in entry.creature_topics:
        return False
    if q:
        needle = q.strip().lower()
        haystack = " ".join(
            [
                entry.creature.name,
                entry.creature.summary,
                entry.paper_title,
                " ".join(entry.research_domains),
                " ".join(entry.creature_roles),
                " ".join(entry.topic_clusters),
                " ".join(entry.discipline_topics),
                " ".join(entry.creature_topics),
            ]
        ).lower()
        if needle and needle not in haystack:
            return False
    return True


def _facet_counts(values) -> list[EcoPoolFacet]:
    counts: dict[str, int] = {}
    for raw in values:
        value = str(raw).strip()
        if not value:
            continue
        counts[value] = counts.get(value, 0) + 1
    return [
        EcoPoolFacet(name=name, count=count)
        for name, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:40]
    ]


def _unique(values) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for value in values:
        key = str(value).strip()
        if key and key not in seen:
            seen.add(key)
            result.append(key)
    return result


def get_creatures_by_ids(
    conn: Connection,
    creature_ids: list[str],
    *,
    user_id: str | None = None,
) -> list[Creature]:
    if not creature_ids:
        return []
    placeholders = ", ".join("?" for _ in creature_ids)
    if user_id:
        rows = conn.execute(
            f"""
            SELECT creatures.*
            FROM creatures
            JOIN papers p ON p.id = creatures.paper_id
            WHERE creatures.id IN ({placeholders}) AND p.user_id = ?
            """,
            [*creature_ids, user_id],
        ).fetchall()
    else:
        rows = conn.execute(
            f"SELECT * FROM creatures WHERE id IN ({placeholders})",
            creature_ids,
        ).fetchall()
    by_id = {row["id"]: row_to_creature(row) for row in rows}
    return [by_id[creature_id] for creature_id in creature_ids if creature_id in by_id]


def update_creature_capture(
    conn: Connection,
    *,
    creature_id: str,
    payload: CreatureCaptureRequest,
    user_id: str | None = None,
) -> Creature | None:
    if user_id:
        row = conn.execute(
            """
            SELECT creatures.*
            FROM creatures
            JOIN papers p ON p.id = creatures.paper_id
            WHERE creatures.id = ? AND p.user_id = ?
            """,
            (creature_id, user_id),
        ).fetchone()
    else:
        row = conn.execute("SELECT * FROM creatures WHERE id = ?", (creature_id,)).fetchone()
    if not row:
        return None

    status = "captured" if payload.action in {"accept", "edit"} else "rejected"
    updates = {
        "status": status,
        "updated_at": now_iso(),
    }
    if payload.action == "edit" and payload.edited_creature:
        allowed = {
            "name",
            "type",
            "summary",
            "rarity",
            "evidence_level",
            "mastery_level",
            "capture_question",
        }
        for key, value in payload.edited_creature.items():
            if key in allowed:
                updates[key] = value
        json_fields = {
            "disciplines": "disciplines_json",
            "source_spans": "source_spans_json",
            "skills": "skills_json",
            "weaknesses": "weaknesses_json",
        }
        for key, column in json_fields.items():
            if key in payload.edited_creature:
                updates[column] = _json_dumps(payload.edited_creature[key])

    set_clause = ", ".join(f"{column} = ?" for column in updates)
    conn.execute(
        f"UPDATE creatures SET {set_clause} WHERE id = ?",
        [*updates.values(), creature_id],
    )
    updated = conn.execute("SELECT * FROM creatures WHERE id = ?", (creature_id,)).fetchone()
    return row_to_creature(updated) if updated else None


def create_llm_trace(
    conn: Connection,
    *,
    prompt_id: str,
    provider: str,
    model: str,
    status: str,
    input_json: dict[str, Any],
    output_json: dict[str, Any] | None = None,
    error: str = "",
    latency_ms: int = 0,
    user_id: str | None = None,
) -> str:
    trace_id = new_id("trace")
    conn.execute(
        """
        INSERT INTO llm_traces
            (id, user_id, prompt_id, provider, model, status, input_json, output_json,
             error, latency_ms, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            trace_id,
            user_id,
            prompt_id,
            provider,
            model,
            status,
            _json_dumps(input_json),
            _json_dumps(output_json or {}),
            error,
            latency_ms,
            now_iso(),
        ),
    )
    return trace_id


def create_fusion_recipe(
    conn: Connection,
    *,
    payload: FusionRecipeRequest,
    raw_output: dict[str, Any],
    user_id: str,
) -> str:
    recipe_id = new_id("recipe")
    conn.execute(
        """
        INSERT INTO fusion_recipes
            (id, user_id, creature_ids_json, mode, status, raw_output_json, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            recipe_id,
            user_id,
            _json_dumps(payload.creature_ids),
            payload.mode,
            "completed",
            _json_dumps(raw_output),
            now_iso(),
        ),
    )
    return recipe_id


def create_agent_run(
    conn: Connection,
    *,
    recipe_id: str,
    agent_name: str,
    role: str,
    input_summary: str,
    output_summary: str,
    output_json: dict[str, Any],
    status: str = "completed",
    llm_trace_id: str | None = None,
) -> AgentRun:
    run = AgentRun(
        id=new_id("agent"),
        recipe_id=recipe_id,
        agent_name=agent_name,
        role=role,
        status=status,
        input_summary=input_summary,
        output_summary=output_summary,
        output_json=output_json,
        llm_trace_id=llm_trace_id,
        created_at=now_iso(),
    )
    conn.execute(
        """
        INSERT INTO agent_runs
            (id, recipe_id, agent_name, role, status, input_summary, output_summary,
             output_json, llm_trace_id, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            run.id,
            run.recipe_id,
            run.agent_name,
            run.role,
            run.status,
            run.input_summary,
            run.output_summary,
            _json_dumps(run.output_json),
            run.llm_trace_id,
            run.created_at,
        ),
    )
    return run


def list_agent_runs_by_recipe(conn: Connection, recipe_id: str) -> list[AgentRun]:
    rows = conn.execute(
        "SELECT * FROM agent_runs WHERE recipe_id = ? ORDER BY created_at ASC",
        (recipe_id,),
    ).fetchall()
    return [row_to_agent_run(row) for row in rows]


def row_to_agent_run(row: Row) -> AgentRun:
    return AgentRun(
        id=row["id"],
        recipe_id=row["recipe_id"],
        agent_name=row["agent_name"],
        role=row["role"],
        status=row["status"],
        input_summary=row["input_summary"],
        output_summary=row["output_summary"],
        output_json=_json_loads(row["output_json"], {}),
        llm_trace_id=row["llm_trace_id"],
        created_at=row["created_at"],
    )


def create_hypothesis(
    conn: Connection,
    *,
    recipe_id: str,
    creature_ids: list[str],
    draft: FusionHypothesisDraft,
    skeptic: SkepticAgentOutput,
) -> Hypothesis:
    created_at = now_iso()
    hypothesis_id = new_id("hypothesis")
    scores = skeptic.scores or {}
    conn.execute(
        """
        INSERT INTO hypotheses
            (id, recipe_id, title, short_pitch, input_creature_ids_json,
             supporting_evidence_json, counter_evidence_json, evidence_gaps_json,
             test_plan_json, risk_points_json, scores_json, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            hypothesis_id,
            recipe_id,
            draft.title,
            draft.short_pitch,
            _json_dumps(creature_ids),
            _json_dumps(draft.supporting_evidence),
            _json_dumps(draft.counter_evidence),
            _json_dumps(draft.evidence_gaps),
            _json_dumps(draft.test_plan),
            _json_dumps(draft.risk_points),
            _json_dumps(scores),
            created_at,
        ),
    )

    steps: list[MechanismStep] = []
    for step in draft.mechanism_chain:
        step_id = new_id("step")
        normalized = MechanismStep(
            step=step.step,
            head=step.head,
            relation=step.relation,
            tail=step.tail,
            claim=step.claim,
        )
        conn.execute(
            """
            INSERT INTO hypothesis_steps
                (id, hypothesis_id, step, head, relation, tail, claim)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                step_id,
                hypothesis_id,
                normalized.step,
                normalized.head,
                normalized.relation,
                normalized.tail,
                normalized.claim,
            ),
        )
        steps.append(normalized)

    quests = [
        create_quest_from_raw(conn, hypothesis_id=hypothesis_id, raw=raw)
        for raw in draft.next_quests
    ]
    critique = create_skeptic_critique(
        conn,
        hypothesis_id=hypothesis_id,
        output=skeptic,
    )
    return Hypothesis(
        id=hypothesis_id,
        recipe_id=recipe_id,
        title=draft.title,
        short_pitch=draft.short_pitch,
        input_creature_ids=creature_ids,
        mechanism_chain=steps,
        supporting_evidence=draft.supporting_evidence,
        counter_evidence=draft.counter_evidence,
        evidence_gaps=draft.evidence_gaps,
        test_plan=draft.test_plan,
        risk_points=draft.risk_points,
        scores=scores,
        quests=quests,
        critique=critique,
        created_at=created_at,
    )


def create_quest_from_raw(conn: Connection, *, hypothesis_id: str, raw: Any) -> Quest:
    if isinstance(raw, str):
        title = raw
        quest_type = "reading"
        description = ""
    elif isinstance(raw, dict):
        title = str(raw.get("title") or raw.get("description") or "未命名 Quest")
        quest_type = _normalize_quest_type(str(raw.get("type") or "reading"))
        description = str(raw.get("description") or "")
    else:
        title = str(raw)
        quest_type = "reading"
        description = ""

    created_at = now_iso()
    quest = Quest(
        id=new_id("quest"),
        hypothesis_id=hypothesis_id,
        title=title,
        type=quest_type,
        description=description,
        status="todo",
        created_at=created_at,
    )
    conn.execute(
        """
        INSERT INTO quests
            (id, hypothesis_id, title, type, description, status, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            quest.id,
            quest.hypothesis_id,
            quest.title,
            quest.type,
            quest.description,
            quest.status,
            quest.created_at,
        ),
    )
    return quest


def create_skeptic_critique(
    conn: Connection,
    *,
    hypothesis_id: str,
    output: SkepticAgentOutput,
) -> SkepticCritique:
    created_at = now_iso()
    critique = SkepticCritique(
        id=new_id("critique"),
        hypothesis_id=hypothesis_id,
        overall_judgment=output.overall_judgment,
        weak_links=output.weak_links,
        overclaims=output.overclaims,
        missing_evidence=output.missing_evidence,
        recommended_revisions=output.recommended_revisions,
        killer_experiments=output.killer_experiments,
        created_at=created_at,
    )
    conn.execute(
        """
        INSERT INTO skeptic_critiques
            (id, hypothesis_id, overall_judgment, weak_links_json,
             overclaims_json, missing_evidence_json, recommended_revisions_json,
             killer_experiments_json, raw_output_json, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            critique.id,
            hypothesis_id,
            critique.overall_judgment,
            _json_dumps(critique.weak_links),
            _json_dumps(critique.overclaims),
            _json_dumps(critique.missing_evidence),
            _json_dumps(critique.recommended_revisions),
            _json_dumps(critique.killer_experiments),
            _json_dumps(output.model_dump()),
            critique.created_at,
        ),
    )
    return critique


def list_hypotheses(conn: Connection, *, user_id: str | None = None) -> list[Hypothesis]:
    if user_id:
        rows = conn.execute(
            """
            SELECT hypotheses.*
            FROM hypotheses
            JOIN fusion_recipes fr ON fr.id = hypotheses.recipe_id
            WHERE fr.user_id = ?
            ORDER BY hypotheses.created_at DESC
            """,
            (user_id,),
        ).fetchall()
    else:
        rows = conn.execute("SELECT * FROM hypotheses ORDER BY created_at DESC").fetchall()
    return [row_to_hypothesis(conn, row) for row in rows]


def row_to_hypothesis(conn: Connection, row: Row) -> Hypothesis:
    step_rows = conn.execute(
        "SELECT * FROM hypothesis_steps WHERE hypothesis_id = ? ORDER BY step ASC",
        (row["id"],),
    ).fetchall()
    steps = [
        MechanismStep(
            step=step_row["step"],
            head=step_row["head"],
            relation=step_row["relation"],
            tail=step_row["tail"],
            claim=step_row["claim"],
        )
        for step_row in step_rows
    ]
    quest_rows = conn.execute(
        "SELECT * FROM quests WHERE hypothesis_id = ? ORDER BY created_at ASC",
        (row["id"],),
    ).fetchall()
    quests = [
        Quest(
            id=quest_row["id"],
            hypothesis_id=quest_row["hypothesis_id"],
            title=quest_row["title"],
            type=quest_row["type"],
            description=quest_row["description"],
            status=quest_row["status"],
            created_at=quest_row["created_at"],
        )
        for quest_row in quest_rows
    ]
    critique_row = conn.execute(
        "SELECT * FROM skeptic_critiques WHERE hypothesis_id = ?",
        (row["id"],),
    ).fetchone()
    critique = None
    if critique_row:
        critique = SkepticCritique(
            id=critique_row["id"],
            hypothesis_id=critique_row["hypothesis_id"],
            overall_judgment=critique_row["overall_judgment"],
            weak_links=_json_loads(critique_row["weak_links_json"], []),
            overclaims=_json_loads(critique_row["overclaims_json"], []),
            missing_evidence=_json_loads(critique_row["missing_evidence_json"], []),
            recommended_revisions=_json_loads(critique_row["recommended_revisions_json"], []),
            killer_experiments=_json_loads(critique_row["killer_experiments_json"], []),
            created_at=critique_row["created_at"],
        )
    return Hypothesis(
        id=row["id"],
        recipe_id=row["recipe_id"],
        title=row["title"],
        short_pitch=row["short_pitch"],
        input_creature_ids=_json_loads(row["input_creature_ids_json"], []),
        mechanism_chain=steps,
        supporting_evidence=_json_loads(row["supporting_evidence_json"], []),
        counter_evidence=_json_loads(row["counter_evidence_json"], []),
        evidence_gaps=_json_loads(row["evidence_gaps_json"], []),
        test_plan=_json_loads(row["test_plan_json"], {}),
        risk_points=_json_loads(row["risk_points_json"], []),
        scores=_json_loads(row["scores_json"], {}),
        quests=quests,
        critique=critique,
        created_at=row["created_at"],
    )


def _normalize_quest_type(raw: str) -> str:
    aliases = {
        "read": "reading",
        "reading": "reading",
        "evidence": "evidence",
        "method": "method",
        "writing": "writing",
        "experiment": "experiment",
        "实验": "experiment",
        "证据": "evidence",
        "阅读": "reading",
        "方法": "method",
        "写作": "writing",
    }
    return aliases.get(raw.lower(), "reading")
