from __future__ import annotations

from .models import Creature


DOMAIN_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("AI for Science", ("scientific discovery", "ai for science", "science", "科研", "科学发现", "protein", "bio", "material")),
    ("LLM Agents", ("agent", "llm", "大语言模型", "研究代理", "工具调用", "tool use", "workflow", "自动化")),
    ("Evaluation & Benchmarking", ("benchmark", "evaluation", "评估", "评价", "量表", "准则", "rubric", "metric", "测评")),
    ("Computational Biology", ("protein", "sequence", "single-cell", "spatial", "omics", "蛋白", "组学", "空间")),
    ("Biomedicine", ("tumor", "immune", "clinical", "therapy", "patient", "肿瘤", "免疫", "临床", "治疗")),
    ("NLP", ("nlp", "natural language", "summarization", "语言", "文本", "摘要")),
    ("Data & Knowledge Systems", ("knowledge graph", "dataset", "database", "ontology", "知识图谱", "数据集", "数据库")),
]

ROLE_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("核心概念", ("concept", "概念", "framework", "principle")),
    ("方法工具", ("method", "tool", "pipeline", "algorithm", "model", "方法", "工具", "模型", "算法")),
    ("数据资源", ("dataset", "data", "benchmark", "corpus", "数据集", "数据资源", "基准")),
    ("评价指标", ("metric", "score", "rubric", "scale", "evaluation", "指标", "量表", "评分", "评估")),
    ("机制假说", ("mechanism", "causal", "pathway", "机制", "因果", "通路", "假说")),
    ("局限风险", ("limitation", "risk", "bias", "failure", "局限", "风险", "偏差", "失败")),
    ("实验设计", ("experiment", "validation", "protocol", "实验", "验证", "方案")),
]

CLUSTER_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("LLM Agent", ("agent", "llm", "大语言模型", "研究代理", "scientific agent")),
    ("Tool Use", ("tool", "multitool", "工具", "工具调用", "工具集成")),
    ("Scientific Discovery", ("scientific discovery", "idea generation", "科学发现", "研究构思", "科研")),
    ("Benchmark Evaluation", ("benchmark", "evaluation", "rubric", "metric", "基准", "评估", "量表", "准则")),
    ("Knowledge Graph", ("knowledge graph", "ontology", "知识图谱", "本体")),
    ("Spatial Biology", ("spatial", "neighborhood", "空间", "细胞邻域", "空间组学")),
    ("Immunotherapy Response", ("immunotherapy", "therapy response", "immune", "免疫治疗", "治疗应答")),
    ("Protein Design", ("protein", "sequence", "蛋白", "序列")),
    ("Clinical AI", ("clinical", "medical", "patient", "临床", "医疗", "患者")),
    ("Risk & Limitation", ("limitation", "risk", "bias", "局限", "风险", "偏差")),
]

TYPE_ROLE_DEFAULTS = {
    "concept": "核心概念",
    "method": "方法工具",
    "mechanism": "机制假说",
    "dataset": "数据资源",
    "metric": "评价指标",
    "limitation": "局限风险",
}


def classify_creature(creature: Creature, *, paper_title: str = "", paper_abstract: str = "") -> dict[str, list[str]]:
    text = _taxonomy_text(creature, paper_title=paper_title, paper_abstract=paper_abstract)
    domains = _match_rules(text, DOMAIN_RULES) or ["General Research"]
    roles = _match_rules(text, ROLE_RULES)
    default_role = TYPE_ROLE_DEFAULTS.get(creature.type)
    if default_role and default_role not in roles:
        roles.insert(0, default_role)
    clusters = _match_rules(text, CLUSTER_RULES)
    if not clusters:
        clusters = _fallback_clusters(creature)
    return {
        "research_domains": domains[:3],
        "creature_roles": roles[:3] or ["核心概念"],
        "topic_clusters": clusters[:4],
    }


def _taxonomy_text(creature: Creature, *, paper_title: str, paper_abstract: str) -> str:
    parts = [
        creature.name,
        creature.type,
        creature.summary,
        creature.capture_question,
        " ".join(creature.disciplines),
        " ".join(creature.skills),
        " ".join(creature.weaknesses),
        paper_title,
        paper_abstract,
    ]
    return " ".join(part for part in parts if part).lower()


def _match_rules(text: str, rules: list[tuple[str, tuple[str, ...]]]) -> list[str]:
    return [label for label, keywords in rules if any(keyword.lower() in text for keyword in keywords)]


def _fallback_clusters(creature: Creature) -> list[str]:
    discipline = next((item.strip() for item in creature.disciplines if item.strip()), "")
    return [discipline or TYPE_ROLE_DEFAULTS.get(creature.type, "General Topic")]
