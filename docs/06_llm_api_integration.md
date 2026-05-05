# 06. LLM API Integration

## Goal

后续用户会在环境中提供可调用大模型的 key。Research Safari 应通过统一 LLM provider abstraction 使用这些 key，避免业务代码直接依赖特定厂商。

## Environment Variables

```bash
OPENAI_API_KEY=
OPENAI_BASE_URL=https://api.openai.com/v1
RESEARCH_SAFARI_MODEL=
RESEARCH_SAFARI_SMALL_MODEL=
RESEARCH_SAFARI_EMBEDDING_MODEL=
```

也可以后续扩展：

```bash
ANTHROPIC_API_KEY=
GOOGLE_API_KEY=
DEEPSEEK_API_KEY=
```

## Provider Interface

```python
class LLMProvider:
    def generate_json(self, *, prompt_id: str, messages: list[dict], schema: dict) -> dict:
        ...

    def generate_text(self, *, prompt_id: str, messages: list[dict]) -> str:
        ...

    def embed(self, *, texts: list[str]) -> list[list[float]]:
        ...
```

## Model Routing

| Task | Model Class |
| --- | --- |
| PDF section cleanup | small |
| Creature extraction | strong structured output |
| Companion chat | conversational strong |
| Fusion generation | strongest reasoning |
| Skeptic critique | strongest reasoning |
| Embedding | embedding model |

## Structured Output Rules

所有关键 agent 输出都应使用 JSON schema 约束：

1. Creature extraction。
2. Hypothesis generation。
3. Skeptic critique。
4. Quest planning。
5. Memory update。

如果模型输出无法解析：

```text
first failure -> repair prompt
second failure -> mark job failed with trace
manual retry -> allowed from UI
```

## Trace Record

每次调用记录：

```json
{
  "trace_id": "trace_001",
  "prompt_id": "fusion_alchemist.v0.1",
  "provider": "openai",
  "model": "configured-model",
  "input_hash": "...",
  "output_hash": "...",
  "latency_ms": 1200,
  "usage": {
    "input_tokens": 1000,
    "output_tokens": 600
  },
  "status": "success"
}
```

## Safety and Scientific Integrity

1. Agent 不允许伪造引用。
2. 缺少证据时必须输出 evidence_gap。
3. 假设必须区分 confirmed / plausible / speculative。
4. 用户编辑结果应保留原始模型输出。
5. 高风险建议必须提示需要专家验证。

