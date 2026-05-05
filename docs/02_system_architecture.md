# 02. System Architecture

## Architecture Goal

Research Safari 应该从第一天开始就是独立项目，采用清晰的领域边界和可替换的 LLM provider。任何从旧项目中借鉴的能力都应被重新实现为通用服务，而不是复制粘贴依赖。

## High-level Components

```text
apps/
  web                    # 前端产品界面
  api                    # HTTP API / auth / orchestration
packages/
  ingestion              # PDF, DOI, URL, abstract parsing
  extraction             # Creature extraction and paper habitat construction
  memory                 # user profile, companion memory, reading history
  graph                  # knowledge graph and relation traversal
  fusion                 # concept fusion and hypothesis generation
  scoring                # novelty, testability, evidence, risk scoring
  game_rules             # capture, growth, evolution, quest rules
  llm                    # provider abstraction, prompts, tracing
  schemas                # shared domain models
workers/
  paper_worker           # async paper parsing
  evidence_worker        # evidence retrieval and citation verification
  fusion_worker          # long-running fusion jobs
```

当前目录先完成设计层；后续进入实现时可以按上述结构创建 monorepo。

## Runtime View

```text
User
  -> Web App
  -> API Gateway
  -> Orchestrator
  -> Task Queue
  -> Workers
  -> LLM Provider
  -> Postgres / Vector DB / Object Storage
```

## Recommended Stack

| Layer | Recommendation | Reason |
| --- | --- | --- |
| Web | Next.js + React | 适合做复杂交互和后续部署 |
| API | FastAPI | Python 生态适合 PDF、NLP、LLM pipeline |
| Database | PostgreSQL | 先用关系模型保证可维护性 |
| Vector | pgvector | MVP 阶段减少额外依赖 |
| Queue | Celery + Redis | 解析论文和 fusion 都适合异步 |
| File Storage | Local FS first, S3 later | 先低成本启动，后续可迁移 |
| LLM | Provider abstraction | 避免业务代码绑定模型厂商 |

## Storage Design

### PostgreSQL

存储核心实体：users, papers, creatures, evidence_items, hypotheses, quests, companion_memory。

### pgvector

存储 paper chunks、creature descriptions、hypothesis summaries 的 embedding，用于相似检索和证据召回。

### Object Storage

存储 PDF、解析后的 markdown、图表截图、导出报告。

## Pipeline: Paper to Creatures

```text
Input Paper
  -> Parse metadata
  -> Extract sections
  -> Chunk text
  -> Build paper summary
  -> Extract candidate creatures
  -> Normalize names and disciplines
  -> Attach source spans
  -> Score rarity, evidence level, mastery seed
  -> Return Paper Habitat
```

## Pipeline: Creatures to Hypothesis

```text
Selected Creatures
  -> Retrieve related evidence
  -> Retrieve counter evidence
  -> Generate mechanism candidates
  -> Build 3-5 step causal / mechanistic chains
  -> Skeptic critique
  -> Score novelty, testability, risk
  -> Produce next quests
```

## API Boundary

前端只调用 API，不直接调用 LLM。API 层负责：

1. 鉴权和用户隔离。
2. 创建异步任务。
3. 查询任务状态。
4. 读取标准化领域对象。
5. 记录 LLM trace 和成本。

## Observability

每次 LLM 调用都需要记录：

1. provider, model, prompt version。
2. input hash, output hash。
3. token usage, latency, cost。
4. parsing success / failure。
5. human edit distance if edited by user。

