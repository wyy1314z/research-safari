from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


CreatureType = Literal["concept", "method", "mechanism", "dataset", "metric", "limitation"]
CreatureRarity = Literal["common", "uncommon", "rare", "legendary"]
CreatureStatus = Literal["candidate", "captured", "rejected"]
CaptureAction = Literal["accept", "edit", "reject"]
FusionMode = Literal["conservative", "exploratory", "experimental"]
QuestType = Literal["reading", "evidence", "method", "writing", "experiment"]


class PaperCreate(BaseModel):
    title: str = Field(..., min_length=1)
    abstract: str = ""
    raw_text: str = ""


class UserPublic(BaseModel):
    id: str
    username: str
    created_at: str


class AuthRequest(BaseModel):
    username: str
    password: str


class AuthResponse(BaseModel):
    user: UserPublic
    api_token: str | None = None


class LLMConfigRequest(BaseModel):
    openai_api_key: str = Field(..., min_length=1)
    openai_base_url: str = Field(..., min_length=1)
    model: str = Field(..., min_length=1)


class LLMConfigResponse(BaseModel):
    configured: bool
    openai_base_url: str
    model: str
    api_key_preview: str = ""
    saved_path: str = ""


class Paper(BaseModel):
    id: str
    title: str
    abstract: str = ""
    raw_text: str = ""
    created_at: str


class PaperPdfUploadResponse(BaseModel):
    paper: Paper
    filename: str
    saved_path: str
    page_count: int
    extracted_characters: int
    abstract_source: str


class LiteratureArticle(BaseModel):
    title: str
    authors: list[str] = Field(default_factory=list)
    venue: str = ""
    publication_year: int | None = None
    publication_date: str = ""
    doi: str = ""
    url: str = ""
    abstract: str = ""
    source: str = ""
    relevance_note: str = ""


class LiteratureRecommendationResponse(BaseModel):
    target_type: Literal["paper", "creature", "query"]
    target_id: str | None = None
    query: str
    original_query: str = ""
    limit: int
    provider: str
    articles: list[LiteratureArticle] = Field(default_factory=list)
    generated_at: str
    warning: str = ""


class LiteratureImportRequest(BaseModel):
    article: LiteratureArticle


class SourceSpan(BaseModel):
    paper_id: str | None = None
    section: str = ""
    text: str = ""


class CreatureCandidate(BaseModel):
    name: str
    type: CreatureType = "concept"
    summary: str
    disciplines: list[str] = Field(default_factory=list)
    source_spans: list[SourceSpan] = Field(default_factory=list)
    rarity: CreatureRarity = "common"
    evidence_level: int = Field(default=1, ge=0, le=5)
    mastery_level: int = Field(default=0, ge=0, le=5)
    skills: list[str] = Field(default_factory=list)
    weaknesses: list[str] = Field(default_factory=list)
    capture_question: str = ""


class Creature(BaseModel):
    id: str
    paper_id: str
    habitat_id: str | None = None
    name: str
    type: CreatureType
    summary: str
    disciplines: list[str] = Field(default_factory=list)
    source_spans: list[SourceSpan] = Field(default_factory=list)
    rarity: CreatureRarity = "common"
    evidence_level: int = Field(default=0, ge=0, le=5)
    mastery_level: int = Field(default=0, ge=0, le=5)
    skills: list[str] = Field(default_factory=list)
    weaknesses: list[str] = Field(default_factory=list)
    capture_question: str = ""
    status: CreatureStatus = "candidate"
    created_at: str
    updated_at: str


class EcoPoolCreature(BaseModel):
    creature: Creature
    paper_title: str
    paper_topic: str
    discipline_topics: list[str] = Field(default_factory=list)
    creature_topics: list[str] = Field(default_factory=list)
    research_domains: list[str] = Field(default_factory=list)
    creature_roles: list[str] = Field(default_factory=list)
    topic_clusters: list[str] = Field(default_factory=list)


class EcoPoolFacet(BaseModel):
    name: str
    count: int


class EcoPoolResponse(BaseModel):
    creatures: list[EcoPoolCreature] = Field(default_factory=list)
    discipline_topics: list[EcoPoolFacet] = Field(default_factory=list)
    paper_topics: list[EcoPoolFacet] = Field(default_factory=list)
    creature_topics: list[EcoPoolFacet] = Field(default_factory=list)
    research_domains: list[EcoPoolFacet] = Field(default_factory=list)
    creature_roles: list[EcoPoolFacet] = Field(default_factory=list)
    topic_clusters: list[EcoPoolFacet] = Field(default_factory=list)


class CreatureExtractorOutput(BaseModel):
    paper_habitat_summary: str
    creatures: list[CreatureCandidate] = Field(default_factory=list)
    hidden_quests: list[str] = Field(default_factory=list)


class PaperHabitat(BaseModel):
    id: str
    paper_id: str
    summary: str
    hidden_quests: list[str] = Field(default_factory=list)
    creatures: list[Creature] = Field(default_factory=list)
    created_at: str


class HabitatBuildResponse(BaseModel):
    habitat: PaperHabitat
    llm_trace_id: str | None = None
    provider: str


class CreatureCaptureRequest(BaseModel):
    action: CaptureAction
    edited_creature: dict[str, Any] | None = None


class MechanismStep(BaseModel):
    step: int
    head: str
    relation: str
    tail: str
    claim: str


class TestPlan(BaseModel):
    minimal_dataset: str = ""
    method: str = ""
    expected_observation: str = ""
    failure_signal: str = ""


class Quest(BaseModel):
    id: str
    hypothesis_id: str
    title: str
    type: QuestType = "reading"
    description: str = ""
    status: str = "todo"
    created_at: str


class SkepticCritique(BaseModel):
    id: str
    hypothesis_id: str
    overall_judgment: str = ""
    weak_links: list[str] = Field(default_factory=list)
    overclaims: list[str] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)
    recommended_revisions: list[str] = Field(default_factory=list)
    killer_experiments: list[str] = Field(default_factory=list)
    created_at: str


class Hypothesis(BaseModel):
    id: str
    recipe_id: str
    title: str
    short_pitch: str = ""
    input_creature_ids: list[str] = Field(default_factory=list)
    mechanism_chain: list[MechanismStep] = Field(default_factory=list)
    supporting_evidence: list[Any] = Field(default_factory=list)
    counter_evidence: list[Any] = Field(default_factory=list)
    evidence_gaps: list[str] = Field(default_factory=list)
    test_plan: dict[str, Any] = Field(default_factory=dict)
    risk_points: list[str] = Field(default_factory=list)
    scores: dict[str, float] = Field(default_factory=dict)
    quests: list[Quest] = Field(default_factory=list)
    critique: SkepticCritique | None = None
    created_at: str


class FusionRecipeRequest(BaseModel):
    creature_ids: list[str] = Field(..., min_length=2, max_length=4)
    mode: FusionMode = "experimental"


class FusionHypothesisDraft(BaseModel):
    title: str
    short_pitch: str = ""
    input_creature_names: list[str] = Field(default_factory=list)
    mechanism_chain: list[MechanismStep] = Field(default_factory=list)
    supporting_evidence: list[Any] = Field(default_factory=list)
    counter_evidence: list[Any] = Field(default_factory=list)
    evidence_gaps: list[str] = Field(default_factory=list)
    test_plan: dict[str, Any] = Field(default_factory=dict)
    risk_points: list[str] = Field(default_factory=list)
    next_quests: list[Any] = Field(default_factory=list)


class FusionAlchemistOutput(BaseModel):
    hypotheses: list[FusionHypothesisDraft] = Field(default_factory=list)


class SkepticAgentOutput(BaseModel):
    overall_judgment: str = ""
    scores: dict[str, float] = Field(default_factory=dict)
    weak_links: list[str] = Field(default_factory=list)
    overclaims: list[str] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)
    recommended_revisions: list[str] = Field(default_factory=list)
    killer_experiments: list[str] = Field(default_factory=list)


class AgentRun(BaseModel):
    id: str
    recipe_id: str
    agent_name: str
    role: str
    status: str = "completed"
    input_summary: str = ""
    output_summary: str = ""
    output_json: dict[str, Any] = Field(default_factory=dict)
    llm_trace_id: str | None = None
    created_at: str


class FusionRunResponse(BaseModel):
    recipe_id: str
    hypotheses: list[Hypothesis]
    llm_trace_ids: list[str] = Field(default_factory=list)
    agent_runs: list[AgentRun] = Field(default_factory=list)
    provider: str


class HistoryResponse(BaseModel):
    papers: list[Paper] = Field(default_factory=list)
    creatures: list[Creature] = Field(default_factory=list)
    hypotheses: list[Hypothesis] = Field(default_factory=list)


class HealthResponse(BaseModel):
    status: str
    app: str
    database_path: str
    llm_provider: str
    model_configured: bool
    openai_base_url: str = ""
    model: str = ""
