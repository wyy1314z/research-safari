# 07. MVP Roadmap

## MVP Definition

第一版只做一个完整闭环：

```text
论文输入
  -> Paper Habitat
  -> Creature 捕捉
  -> Companion 讨论
  -> Concept Fusion
  -> Hypothesis + Skeptic Critique + Quest
```

## Phase 0: Design Freeze

Deliverables:

1. 产品框架文档。
2. 系统架构文档。
3. Agent 设计。
4. 数据模型。
5. API 草案。
6. Prompt 初稿。

Exit criteria:

1. 可以用一篇论文手工模拟完整流程。
2. 所有核心实体都有 JSON 表达。
3. LLM key 接入方式明确。

## Phase 1: Local Prototype

Deliverables:

1. FastAPI backend。
2. Local Postgres or SQLite。
3. Basic paper text input。
4. Creature extraction endpoint。
5. Minimal Creature Dex UI。

Exit criteria:

1. 粘贴论文摘要后能生成 5-8 个 Creature。
2. 用户可以 accept / edit / reject。
3. 结果持久化。

## Phase 2: Companion and Memory

Deliverables:

1. Companion chat endpoint。
2. User profile memory。
3. Creature-aware retrieval。
4. Memory update trace。

Exit criteria:

1. Companion 能引用用户已捕捉 Creature。
2. Companion 能指出用户当前知识缺口。
3. 用户可以要求生成阅读建议。

## Phase 3: Fusion Lab

Deliverables:

1. Fusion recipe UI。
2. Hypothesis generation worker。
3. Skeptic critique。
4. Quest planning。

Exit criteria:

1. 选择 2-4 个 Creature 后生成结构化 Hypothesis。
2. 每个 Hypothesis 都有机制链和风险点。
3. 每个 Hypothesis 至少生成 3 个 next quests。

## Phase 4: Evidence Layer

Deliverables:

1. Paper chunk embedding。
2. Evidence retrieval。
3. Supporting / counter evidence cards。
4. Evidence level scoring。

Exit criteria:

1. Hypothesis 能关联已有证据。
2. 系统能明确列出 evidence_gap。
3. 用户可以手动添加证据。

## Suggested Build Order

1. schemas。
2. LLM provider。
3. Creature extraction。
4. Paper Habitat UI。
5. Creature Dex。
6. Companion retrieval。
7. Fusion worker。
8. Skeptic critique。
9. Quest board。

