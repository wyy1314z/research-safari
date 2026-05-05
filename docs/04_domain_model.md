# 04. Domain Model

## Core Entities

| Entity | Meaning |
| --- | --- |
| User | 用户账户 |
| Paper | 论文元数据和解析结果 |
| PaperHabitat | 单篇论文生成的可探索地图 |
| Creature | 概念、方法、数据集、机制等知识精灵 |
| EvidenceItem | 支持或反驳某个 Creature / Relation / Hypothesis 的证据 |
| CreatureRelation | Creature 之间的关系 |
| CompanionProfile | 用户长期研究画像 |
| FusionRecipe | 一次融合输入 |
| Hypothesis | 结构化研究假设 |
| Quest | 下一步科研任务 |
| EvolutionEvent | Creature 或 Companion 的成长记录 |

## Creature Types

| Type | Description |
| --- | --- |
| concept | 领域概念 |
| method | 技术、算法、实验方法 |
| mechanism | 机制或因果路径 |
| dataset | 数据集、队列、实验资源 |
| metric | 评价指标 |
| limitation | 局限、争议或风险 |

## Creature Fields

```json
{
  "id": "creature_001",
  "name": "空间免疫邻域",
  "type": "concept",
  "summary": "描述肿瘤组织中免疫细胞与周围细胞的空间关系模式。",
  "disciplines": ["tumor immunology", "spatial transcriptomics"],
  "source_paper_ids": ["paper_001"],
  "source_spans": [
    {
      "paper_id": "paper_001",
      "section": "Results",
      "text": "..."
    }
  ],
  "rarity": "rare",
  "evidence_level": 2,
  "mastery_level": 1,
  "skills": ["机制解释", "跨域融合"],
  "weaknesses": ["因果证据不足"]
}
```

## Hypothesis Fields

```json
{
  "id": "hypothesis_001",
  "title": "空间免疫邻域可预测免疫治疗响应",
  "input_creature_ids": ["creature_001", "creature_002", "creature_003"],
  "mechanism_chain": [
    {
      "step": 1,
      "head": "空间免疫邻域",
      "relation": "影响",
      "tail": "免疫细胞互作",
      "claim": "空间邻域结构可能改变局部免疫细胞之间的互作机会。"
    }
  ],
  "supporting_evidence_ids": [],
  "counter_evidence_ids": [],
  "scores": {
    "novelty": 0.67,
    "testability": 0.82,
    "mechanistic_clarity": 0.74,
    "evidence_strength": 0.48,
    "risk": 0.41
  },
  "risk_points": ["相关性可能被误判为因果性"],
  "next_quest_ids": ["quest_001"]
}
```

## Graph Relations

| Relation | Meaning |
| --- | --- |
| APPEARS_IN | Creature appears in Paper |
| SUPPORTED_BY | Creature or Hypothesis supported by EvidenceItem |
| CONTRADICTED_BY | Creature or Hypothesis contradicted by EvidenceItem |
| RELATED_TO | Weak semantic relation |
| ENABLES | Method enables Concept / Hypothesis testing |
| FUSES_WITH | Creature can be fused with another Creature |
| EVOLVED_FROM | Creature evolved from earlier version |

## Scores

| Score | Range | Meaning |
| --- | --- | --- |
| rarity | common / uncommon / rare / legendary | 概念稀有度和跨域性 |
| evidence_level | 0-5 | 证据成熟度 |
| mastery_level | 0-5 | 用户掌握度 |
| novelty | 0-1 | 假设新颖性 |
| testability | 0-1 | 可验证性 |
| risk | 0-1 | 失败或过度推断风险 |

