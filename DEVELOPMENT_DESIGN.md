# Development Design

本文是 Research Safari 的开发总设计。它用于把产品想象落到工程任务，后续实现时优先遵循本文，再参考 `docs/` 下的细分文档。

## 1. Project Identity

Research Safari 是一个独立科研 agent 系统，目标是把论文阅读、个人科研记忆和跨学科假设生成整合为一个可持续使用的产品。

核心不是“给文献管理器加游戏皮肤”，而是建立一个新的科研知识对象体系：

```text
Paper -> Habitat -> Creature -> Evidence -> Companion Memory -> Fusion -> Hypothesis -> Quest
```

## 2. MVP Product Shape

第一版页面只需要 5 个：

| Page | Purpose |
| --- | --- |
| Paper Habitat | 导入论文、查看栖息地摘要、捕捉 Creature |
| Creature Dex | 查看、编辑、筛选已捕捉 Creature |
| Companion Room | 与长期研究伙伴对话 |
| Fusion Lab | 选择多个 Creature 生成假设 |
| Quest Board | 查看下一步阅读、证据、实验和写作任务 |

第一版不做复杂社交、不做多人对战、不做完整游戏经济系统。

## 3. Backend Modules

### ingestion

负责把用户输入变成标准 Paper。

Initial scope:

1. 接收 title / abstract / raw_text。
2. 后续支持 PDF parsing。
3. 生成 paper sections。

### extraction

负责构建 Paper Habitat 和 Creature candidates。

Initial scope:

1. 调用 `creature_extractor.v0.1`。
2. 解析 structured JSON。
3. 保存 creature candidate。
4. 等待用户 accept / edit / reject。

### memory

负责 Companion Profile 和用户长期画像。

Initial scope:

1. 保存 research interests。
2. 保存 user accepted creatures。
3. 保存 active hypotheses and quests。
4. 从 Companion 输出中提取 memory_updates。

### fusion

负责从多个 Creature 生成 Hypothesis。

Initial scope:

1. 创建 FusionRecipe。
2. 调用 `fusion_alchemist.v0.1`。
3. 调用 `skeptic_agent.v0.1`。
4. 合并 critique 和 revised hypothesis。
5. 生成 quests。

### llm

负责统一模型调用。

Initial scope:

1. 读取环境变量。
2. 实现 `generate_json`。
3. 实现 prompt version trace。
4. 支持失败重试和 JSON repair。

## 4. Suggested Implementation Stack

| Component | First Choice |
| --- | --- |
| Backend | FastAPI |
| Frontend | Next.js |
| DB for MVP | PostgreSQL + pgvector |
| Queue | Redis + Celery |
| PDF parsing | PyMuPDF / marker later |
| Auth | Local dev user first |
| LLM | OpenAI-compatible endpoint first |

如果想极快启动，也可以第一周先用 FastAPI + SQLite + raw text input，等闭环跑通后再迁移 PostgreSQL。

## 5. API First Milestone

第一批 API：

```text
POST /papers
POST /papers/{paper_id}/habitat
GET  /jobs/{job_id}
GET  /creatures
POST /creatures/{creature_id}/capture
POST /companion/chat
POST /fusion/recipes
GET  /hypotheses
GET  /quests
```

详见 `api/openapi_draft.yaml`。

## 6. Data First Milestone

第一批数据库表：

```text
users
papers
paper_sections
paper_habitats
creatures
creature_source_spans
creature_events
companion_profiles
fusion_recipes
hypotheses
hypothesis_steps
skeptic_critiques
quests
llm_traces
```

## 7. LLM Call Flow

### Creature Extraction

```text
paper text
  -> prompt creature_extractor.v0.1
  -> JSON schema validation
  -> candidate creatures
  -> user capture action
```

### Companion Chat

```text
user message
  -> retrieve profile + creatures + active quests
  -> prompt companion_agent.v0.1
  -> response + memory_updates
  -> persist memory updates after validation
```

### Fusion

```text
selected creature ids
  -> load creature summaries and evidence
  -> prompt fusion_alchemist.v0.1
  -> prompt skeptic_agent.v0.1
  -> save hypothesis, critique, quests
```

## 8. Quality Bar

一个输出只有满足以下条件才算合格：

1. 可解析为 JSON。
2. 关键科学判断有来源或明确标记 evidence_gap。
3. 假设必须包含机制链。
4. Quest 必须能被用户实际执行。
5. 游戏化表达不能扭曲科学含义。

## 9. Development Order

推荐按这个顺序做：

1. 建 FastAPI 项目骨架。
2. 建 domain models and database migrations。
3. 实现 LLM provider。
4. 实现 paper raw text input。
5. 实现 creature extraction。
6. 实现 capture workflow。
7. 实现 Creature Dex UI。
8. 实现 Companion Chat。
9. 实现 Fusion Lab。
10. 实现 Skeptic critique and Quest Board。

## 10. Near-term Non-goals

第一版暂时不做：

1. 多用户协作。
2. 复杂权限系统。
3. 自动全文联网检索。
4. 真实游戏战斗系统。
5. 多模型 benchmark。
6. 论文级别自动真伪判断。

