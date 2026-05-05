# 08. Independent Project Boundary

## Independence Principle

Research Safari 是独立项目。它可以借鉴 `/ssd/wangyuyang/git/benchmark` 的经验，但不能在架构上依赖它。

## What Can Be Borrowed Conceptually

| Borrowed Idea | New Implementation |
| --- | --- |
| 结构化抽取 | Creature Extractor |
| 三步假设链 | Hypothesis mechanism_chain |
| Pairwise evaluation | Skeptic scoring and future annotation |
| 中文清洗和术语归一 | Creature normalization |
| 多模型结果比较 | Future model arena |
| 标注工具体验 | Future hypothesis review UI |

## What Should Not Be Coupled

1. 不 import benchmark Python modules。
2. 不复用 benchmark configs。
3. 不依赖 benchmark outputs。
4. 不把旧 prompt 作为唯一 prompt 来源。
5. 不让旧数据格式污染新领域模型。

## Migration Strategy

如果后续想把旧项目中的样例数据用于 demo，应走导入器：

```text
benchmark output jsonl
  -> adapter script
  -> Research Safari canonical schema
  -> seed database
```

adapter 只存在于 tools/importers 中，不进入核心业务包。

## Naming Differences

| Old Concept | Research Safari Concept |
| --- | --- |
| struct extraction | paper habitat construction |
| hypothesis generation | fusion hypothesis incubation |
| query levels | research intent / quest hierarchy |
| benchmark metrics | scientific and gameplay scores |

