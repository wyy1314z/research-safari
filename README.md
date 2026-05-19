# Research Safari

Research Safari 是一个面向科研探索场景的 Agent MVP。它把论文阅读、概念抽取、研究偏好沉淀和跨学科假设生成串成一个连续闭环，目标不是做“文献管理器加聊天框”，而是把科研过程拆成一套可追踪、可积累、可迭代的知识对象。

```text
Paper -> Habitat -> Creature -> EcoPool -> Fusion -> Hypothesis -> Quest
```

当前仓库已经包含一个可运行的 FastAPI + SQLite + 单页前端 MVP，并提供 PDF 导入、论文结构化抽取、Creature 捕捉、Fusion 假设生成和 Literature Scout 检索能力。

## 项目预览

![Research Safari overview](docs/assets/readme-hero.svg)

![Research Safari core loop](docs/assets/readme-loop.svg)

![Research Safari architecture](docs/assets/readme-architecture.svg)

## 项目能力

- 上传论文 PDF 或手动创建 Paper。
- 自动构建 Paper Habitat，并抽取 concept / method / dataset / mechanism 等 Creature。
- 把已捕捉 Creature 汇总进 EcoPool，支持按主题筛选和继续追踪相关文献。
- 基于 2 到 4 个 Creature 运行 Fusion，生成结构化 Hypothesis、Skeptic critique 和下一步 Quest。
- 未配置大模型时默认走 `MockLLMProvider`，方便本地联调全链路。

## 技术栈

- Backend: FastAPI
- Database: SQLite
- LLM access: OpenAI-compatible API with mock fallback
- PDF parsing: `pypdf`
- Frontend: 单文件静态页面，直接由 FastAPI 挂载

## 快速开始

### 1. 克隆并安装依赖

```bash
git clone <your-repo-url>
cd research-safari
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. 准备环境变量

```bash
cp config/.env.example config/.env
```

如果暂时不配置 `OPENAI_API_KEY` 和 `RESEARCH_SAFARI_MODEL`，项目会自动使用 mock provider。

### 3. 初始化数据库

```bash
make init-db
```

等价命令：

```bash
python scripts/init_db.py
```

默认 SQLite 文件位于 `data/research_safari.sqlite3`。

### 4. 启动服务

```bash
make dev
```

等价命令：

```bash
PYTHONPATH=backend uvicorn research_safari.main:app --reload --host 0.0.0.0 --port 8010
```

启动后可访问：

- Web UI: `http://localhost:8010/`
- OpenAPI docs: `http://localhost:8010/docs`
- Health check: `http://localhost:8010/health`

默认本地账号：

```text
username: admin
password: research-safari
```

## 本地验证

初始化后可以直接跑 smoke check：

```bash
make smoke
```

也可以运行基础导入检查：

```bash
make check
```

## LLM 与检索配置

### OpenAI-compatible 模型

在 `config/.env` 中配置：

```bash
OPENAI_API_KEY=...
OPENAI_BASE_URL=https://api.openai.com/v1
RESEARCH_SAFARI_MODEL=...
```

也可以直接在网页启动页填写这三项。页面会调用 `GET /config/llm` 检查配置状态，并通过 `POST /config/llm` 保存到 `config/.env`；保存后会立即更新当前后端进程，无需重启即可继续登录和使用。

如果真实模型调用失败，且 `RESEARCH_SAFARI_LLM_FALLBACK_TO_MOCK=true`，后端会自动退回本地 mock 输出，避免开发流程被卡住。

### Literature Scout

文献检索默认使用 OpenAlex。可以不配 key 直接使用，也可以额外提供：

```bash
RESEARCH_SAFARI_LITERATURE_SEARCH_PROVIDER=openalex
RESEARCH_SAFARI_OPENALEX_API_KEY=...
RESEARCH_SAFARI_OPENALEX_EMAIL=you@example.com
```

前端页面也支持临时输入 OpenAlex API Key。该 key 保存在浏览器本地 `localStorage`，不会写入 SQLite。

## 常用命令

```bash
make install
make init-db
make dev
make smoke
make check
```

CLI 客户端示例：

```bash
python scripts/research_safari_client.py --base-url http://localhost:8010 login admin --password research-safari
python scripts/research_safari_client.py --base-url http://localhost:8010 me
python scripts/research_safari_client.py --base-url http://localhost:8010 papers
python scripts/research_safari_client.py --base-url http://localhost:8010 history
python scripts/research_safari_client.py --base-url http://localhost:8010 upload-pdf /path/to/paper.pdf
```

登录后 token 会保存在 `~/.research_safari_token`。

## 仓库结构

```text
research-safari/
  backend/research_safari/   FastAPI 应用、服务层、模型与静态页面
  scripts/                   初始化、smoke、CLI 客户端脚本
  prompts/                   LLM prompt 模板
  docs/                      产品、架构、领域模型与路线图文档
  api/                       OpenAPI 草稿
  schemas/                   结构化 schema
  examples/                  样例输出
  config/.env.example        本地配置模板
  .github/workflows/ci.yml   GitHub CI smoke workflow
```

## 文档入口

- `docs/01_product_framework.md`: 产品框架
- `docs/02_system_architecture.md`: 系统架构
- `docs/03_agent_system.md`: Agent 系统设计
- `docs/04_domain_model.md`: 领域模型
- `docs/05_game_mechanics.md`: 游戏化机制
- `docs/06_llm_api_integration.md`: LLM 接入方案
- `docs/07_mvp_roadmap.md`: MVP 路线图
- `docs/08_independent_project_boundary.md`: 项目边界
- `DEVELOPMENT_DESIGN.md`: 开发总设计

## 数据与提交约定

- `data/*.sqlite3`、`data/uploads/*`、`.env` 等运行期文件默认被 `.gitignore` 忽略。
- 仓库当前适合按“源码 checkout + 本地运行”的方式开发和演示。
- 如果你准备公开发布到 GitHub，建议在推送前自行补充 `LICENSE`、仓库描述和截图。

## 项目状态

当前阶段为 MVP / Alpha：

- 后端闭环已经可运行。
- 前端是便于演示和验证流程的单页实现。
- 多用户协作、生产级存储、任务队列和更完整的评测体系仍在路线图中。
