# 05. Game Mechanics

## Design Principle

游戏化不能喧宾夺主。所有游戏动作都必须对应真实科研收益。

## Capture

用户导入论文后，系统生成 candidate creatures。用户需要确认、编辑或拒绝这些候选项。

| Action | Research Meaning | Game Feedback |
| --- | --- | --- |
| Accept creature | 确认论文中的重要概念 | 捕捉成功 |
| Edit creature | 人类校正抽取结果 | 品质提升 |
| Reject creature | 排除噪音 | 栖息地净化 |
| Add note | 形成个人理解 | 亲密度提升 |
| Add evidence | 补充支持/反证 | 成长经验 |

## Growth

Creature 成长不靠签到，而靠证据和使用。

| Growth Input | Effect |
| --- | --- |
| Supporting evidence | evidence_level + |
| Counter evidence | robustness + |
| User explanation | mastery_level + |
| Used in fusion | fusion_experience + |
| Validated by quest | evolution eligibility + |

## Evolution

Creature 满足条件后可以进化。

Example:

```text
普通概念: 空间免疫邻域
  -> 证据成熟后进化为: 可操作分析框架
  -> 被实验任务验证后进化为: 研究假设核心机制
```

Evolution conditions:

1. 至少 2 篇论文证据。
2. 至少 1 个反证或风险标记。
3. 用户完成一次解释或笔记。
4. 至少被用于 1 次 fusion。

## Companion Growth

Companion 的成长来自用户真实行为。

| User Pattern | Companion Trait |
| --- | --- |
| 常读综述 | 博学型 |
| 常问反例 | 怀疑型 |
| 常做融合 | 探险型 |
| 常设计实验 | 工程型 |
| 常校正输出 | 严谨型 |

## Fusion Lab

Fusion 不应该只是随机组合。它要支持三种模式：

| Mode | Behavior |
| --- | --- |
| Conservative | 生成证据更稳的假设 |
| Exploratory | 生成跨学科更强的假设 |
| Experimental | 优先生成可实验验证的假设 |

## Quest System

Quest 是连接游戏反馈和科研行动的关键。

| Quest Type | Example |
| --- | --- |
| Reading Quest | 阅读 3 篇支持该机制的论文 |
| Evidence Quest | 寻找一个反例或负结果 |
| Method Quest | 找到可验证该假设的数据集 |
| Writing Quest | 产出 200 字 hypothesis rationale |
| Experiment Quest | 设计最小验证实验 |

## Anti-patterns

避免这些方向：

1. 只给积分、徽章，不提升科研产出。
2. 让用户为了养成而做无意义操作。
3. 生成无法验证的华丽假设。
4. 过度拟人化导致可信度下降。
5. 用游戏术语遮蔽证据不足。

