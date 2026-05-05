# 03. Agent System

## Principle

Research Safari 不使用单一全能 agent，而是采用可审计的 specialist agents。每个 agent 有明确输入、输出和失败边界。

## Agent Team

| Agent | Responsibility | Output |
| --- | --- | --- |
| Safari Guide | 引导用户理解当前 Paper Habitat | reading hints, questions |
| Creature Extractor | 从论文中抽取 Creature | creature candidates |
| Evidence Keeper | 维护支持证据与反证 | evidence cards |
| Companion Agent | 个性化对话和长期记忆 | responses, memory updates |
| Fusion Alchemist | 融合 Creature 生成假设 | hypothesis drafts |
| Skeptic Agent | 审查假设漏洞和过度推断 | critique, risk scores |
| Quest Planner | 把假设转为下一步行动 | quests |

## Agent Orchestration

### Paper Habitat Creation

```text
paper_worker
  -> parse paper
  -> Creature Extractor
  -> Evidence Keeper
  -> Safari Guide summary
  -> persist habitat
```

### Fusion Job

```text
fusion_worker
  -> collect selected creatures
  -> Evidence Keeper retrieval
  -> Fusion Alchemist drafts
  -> Skeptic Agent critique
  -> Fusion Alchemist revision
  -> Quest Planner
  -> persist hypothesis
```

### Companion Chat

```text
user message
  -> retrieve companion profile
  -> retrieve relevant creatures / papers / hypotheses
  -> Companion Agent response
  -> optional memory update
```

## Agent Contract

每个 agent 输出必须满足：

1. JSON-first：先产出可解析结构，再生成展示文案。
2. Evidence-aware：重要判断必须引用 paper_id 或 evidence_id。
3. Uncertainty-aware：不确定时标注 confidence 和 missing evidence。
4. Editable：用户可以编辑，并保存 human corrected version。

## Failure Handling

| Failure | Response |
| --- | --- |
| JSON parsing failed | 自动重试一次，使用 stricter repair prompt |
| Evidence missing | 不强行编造，标注 evidence_gap |
| Hypothesis too vague | Skeptic Agent 要求重写为可验证机制链 |
| Concept duplicated | 使用 normalization and merge candidate |
| User rejects output | 记录 rejection reason，用于改进偏好 |

## Prompt Versioning

所有 prompts 都必须带版本号。例如：

```text
creature_extractor.v0.1
fusion_alchemist.v0.1
skeptic_agent.v0.1
companion_agent.v0.1
```

prompt version 应写入 LLM trace，方便后续评估不同版本质量。

