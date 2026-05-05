# 01. Product Framework

## Product Name

Research Safari：科研精灵探索系统。

## Positioning

Research Safari 不是普通文献管理器，也不是只会总结论文的阅读助手。它的核心是把科研知识转化为可积累、可成长、可组合的对象。

用户每读一篇论文，系统都会生成一个 Paper Habitat；用户从中捕捉 Creature；Creature 被证据、笔记和反例持续培养；多个 Creature 可以在 Fusion Lab 中生成结构化研究假设；Companion Agent 则长期陪伴用户，理解用户的研究方向、知识缺口和偏好。

## Three Pillars

### Paper Safari

把论文变成可探索的知识栖息地。

| Paper Element | Safari Element |
| --- | --- |
| Concept | Concept Creature |
| Method | Skill Creature |
| Dataset | Resource Creature |
| Mechanism | Mechanism Creature |
| Limitation | Risk Marker |
| Future Work | Hidden Quest |
| Citation | Habitat Link |

### Lab Companion

把用户的长期科研画像人格化。

Companion Agent 不只是问答机器人，而是用户知识图谱和研究记忆的自然语言接口。它知道用户捕捉过哪些 Creature、哪些概念还不熟、哪些假设正在孵化、哪些开放问题值得继续追。

### Concept Fusion

把多个 Creature 融合成可检验的跨学科研究假设。

Fusion 输出必须是结构化对象，而不是一句泛泛的 idea。每个 Hypothesis 都需要包含机制链、证据、反证、可验证路径、风险点和下一步 quest。

## User Personas

### Research Student

目标是快速进入新领域，建立概念图鉴，知道下一篇该读什么。

### Domain Researcher

目标是把文献中的证据和反例系统化，寻找新的研究切口。

### Cross-disciplinary Explorer

目标是组合不同领域概念，生成高新颖性但可验证的假设。

### Lab PI or Mentor

目标是查看学生的阅读路径、概念掌握度和假设成熟度。

## Product Loop

```text
Explore -> Capture -> Curate -> Companion -> Fuse -> Critique -> Quest -> Explore
```

| Step | User Action | System Value |
| --- | --- | --- |
| Explore | 导入论文或研究问题 | 构建 Paper Habitat |
| Capture | 确认概念精灵 | 形成结构化知识资产 |
| Curate | 添加笔记、证据、反例 | 提升可信度和掌握度 |
| Companion | 与研究伙伴讨论 | 个性化解释、复盘、规划 |
| Fuse | 选择多个 Creature | 生成跨学科假设 |
| Critique | 接受 Skeptic 审查 | 降低幻觉和空泛 idea |
| Quest | 领取下一步任务 | 连接阅读、验证和实验 |

## North Star Metric

每周产生并被用户保留的高质量 Research Quest 数量。

这个指标比“阅读论文数量”更好，因为它同时衡量：

1. 用户是否真的理解了文献。
2. 系统是否生成了有价值的下一步行动。
3. 游戏化循环是否推动科研进展。

