from __future__ import annotations

import json
import time
from abc import ABC, abstractmethod
from typing import Any

from openai import OpenAI

from .config import settings


class LLMResult:
    def __init__(
        self,
        *,
        data: dict[str, Any],
        provider: str,
        model: str,
        latency_ms: int,
        raw_text: str,
    ) -> None:
        self.data = data
        self.provider = provider
        self.model = model
        self.latency_ms = latency_ms
        self.raw_text = raw_text


class LLMProvider(ABC):
    provider_name: str
    model_name: str

    @abstractmethod
    def generate_json(self, *, prompt_id: str, messages: list[dict[str, str]]) -> LLMResult:
        raise NotImplementedError


class OpenAICompatibleProvider(LLMProvider):
    provider_name = "openai-compatible"

    def __init__(self) -> None:
        if not settings.openai_api_key:
            raise ValueError("OPENAI_API_KEY is not configured")
        if not settings.model:
            raise ValueError("RESEARCH_SAFARI_MODEL is not configured")
        self.model_name = settings.model
        self.client = OpenAI(
            api_key=settings.openai_api_key,
            base_url=settings.openai_base_url,
        )

    def generate_json(self, *, prompt_id: str, messages: list[dict[str, str]]) -> LLMResult:
        started = time.monotonic()
        response = self.client.chat.completions.create(
            model=self.model_name,
            messages=messages,
            response_format={"type": "json_object"},
            temperature=0.2,
        )
        latency_ms = int((time.monotonic() - started) * 1000)
        raw_text = response.choices[0].message.content or "{}"
        return LLMResult(
            data=_parse_json_object(raw_text),
            provider=self.provider_name,
            model=self.model_name,
            latency_ms=latency_ms,
            raw_text=raw_text,
        )


class MockLLMProvider(LLMProvider):
    provider_name = "mock"
    model_name = "mock-research-safari"

    def generate_json(self, *, prompt_id: str, messages: list[dict[str, str]]) -> LLMResult:
        started = time.monotonic()
        if prompt_id.startswith("fusion_alchemist"):
            data = _mock_fusion_output(messages[-1]["content"])
        elif prompt_id.startswith("skeptic_agent"):
            data = _mock_skeptic_output()
        else:
            data = _mock_creature_output(messages[-1]["content"])
        latency_ms = int((time.monotonic() - started) * 1000)
        return LLMResult(
            data=data,
            provider=self.provider_name,
            model=self.model_name,
            latency_ms=latency_ms,
            raw_text=json.dumps(data, ensure_ascii=False),
        )


def _mock_creature_output(user_payload: str) -> dict[str, Any]:
    title = _extract_between(user_payload, '"title": "', '"') or "未命名论文"
    abstract = _extract_between(user_payload, '"abstract": "', '"') or user_payload[:300]
    return {
        "paper_habitat_summary": f"这是一个围绕“{title}”的演示栖息地。请配置 API key 以获得真实 LLM 抽取结果。",
        "creatures": [
            {
                "name": "核心研究问题",
                "type": "concept",
                "summary": f"该论文试图回答的主要科学问题。线索来自摘要：{abstract[:120]}",
                "disciplines": ["research design"],
                "source_spans": [{"section": "Abstract", "text": abstract[:240]}],
                "rarity": "common",
                "evidence_level": 1,
                "skills": ["问题拆解"],
                "weaknesses": ["需要真实模型进一步细化"],
                "capture_question": "这篇论文最核心的问题是什么？"
            },
            {
                "name": "候选机制链",
                "type": "mechanism",
                "summary": "从论文文本中推断出的潜在机制链占位符，用于本地开发联调。",
                "disciplines": ["scientific hypothesis"],
                "source_spans": [{"section": "Raw Text", "text": abstract[:240]}],
                "rarity": "uncommon",
                "evidence_level": 1,
                "skills": ["假设生成", "机制表达"],
                "weaknesses": ["缺少真实证据检索"],
                "capture_question": "这个机制链是否值得后续融合？"
            }
        ],
        "hidden_quests": [
            "配置 OPENAI_API_KEY 和 RESEARCH_SAFARI_MODEL 后重新运行抽取。",
            "为该论文补充更完整的摘要或正文。"
        ]
    }


def _mock_fusion_output(user_payload: str) -> dict[str, Any]:
    try:
        payload = json.loads(user_payload)
        names = [c.get("name", "未知精灵") for c in payload.get("selected_creatures", [])]
    except Exception:
        names = ["概念精灵A", "方法精灵B"]
    title = " × ".join(names[:3]) or "概念融合假设"
    return {
        "hypotheses": [
            {
                "title": f"{title} 的机制融合假设",
                "short_pitch": "这是一个用于本地联调的融合假设。配置真实模型后会生成更具体的科研假设。",
                "input_creature_names": names,
                "mechanism_chain": [
                    {
                        "step": 1,
                        "head": names[0] if names else "概念A",
                        "relation": "影响",
                        "tail": names[1] if len(names) > 1 else "机制B",
                        "claim": "第一个被捕捉的 Creature 可能改变第二个 Creature 所代表的机制或方法适用条件。"
                    },
                    {
                        "step": 2,
                        "head": names[1] if len(names) > 1 else "机制B",
                        "relation": "促进",
                        "tail": "可验证预测",
                        "claim": "这种机制变化可以转化为一个可在数据中观测的预测信号。"
                    }
                ],
                "supporting_evidence": [],
                "counter_evidence": [],
                "evidence_gaps": ["需要真实论文证据和反例检索。"],
                "test_plan": {
                    "minimal_dataset": "至少一个包含相关变量的公开数据集。",
                    "method": "构建基线模型并比较融合特征的增益。",
                    "expected_observation": "融合特征显著提升预测或解释能力。",
                    "failure_signal": "融合特征相对基线没有增益。"
                },
                "risk_points": ["当前为 mock 假设，不应用于真实科研判断。"],
                "next_quests": [
                    {"title": "寻找支持该融合链条的论文证据", "type": "evidence", "description": "至少找到 2 篇支持论文。"},
                    {"title": "寻找一个可能反驳该假设的负结果", "type": "evidence", "description": "优先寻找跨数据集不一致的结果。"},
                    {"title": "写出最小验证实验设计", "type": "experiment", "description": "明确数据、方法、观察指标和失败信号。"}
                ]
            }
        ]
    }


def _mock_skeptic_output() -> dict[str, Any]:
    return {
        "overall_judgment": "promising_but_unproven",
        "scores": {
            "novelty": 0.55,
            "testability": 0.72,
            "mechanistic_clarity": 0.62,
            "evidence_strength": 0.25,
            "risk": 0.58
        },
        "weak_links": ["缺少直接证据连接融合链条中的两个核心环节。"],
        "overclaims": ["不要把预测相关性直接表述为因果机制。"],
        "missing_evidence": ["需要支持证据、反证和跨数据集验证。"],
        "recommended_revisions": ["把假设改写为可验证的最小机制链。"],
        "killer_experiments": ["在独立队列中验证融合特征相对基线是否有增益。"]
    }


def get_llm_provider() -> LLMProvider:
    if settings.llm_provider == "mock":
        return MockLLMProvider()
    if settings.llm_provider in {"auto", "openai"} and settings.has_openai_credentials:
        return OpenAICompatibleProvider()
    return MockLLMProvider()


def _parse_json_object(raw_text: str) -> dict[str, Any]:
    try:
        value = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        start = raw_text.find("{")
        end = raw_text.rfind("}")
        if start >= 0 and end > start:
            value = json.loads(raw_text[start : end + 1])
        else:
            raise ValueError(f"LLM did not return JSON: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError("LLM JSON output must be an object")
    return value


def _extract_between(text: str, start: str, end: str) -> str:
    start_idx = text.find(start)
    if start_idx < 0:
        return ""
    start_idx += len(start)
    end_idx = text.find(end, start_idx)
    if end_idx < 0:
        return ""
    return text[start_idx:end_idx]
