# STATUS — AI TOUHOU TOWN

> 一页说清「做到哪、下一步做什么」。每次会话开始读这一页；结束前更新。
> 最近更新：2026-12-08（B1 工程基线）

## 一句话

东方 Project 语料库 + 自治小镇模拟 + ERA 风文字游戏（`play/`）。当前目标：把「走一步改一步」改成「批次交付 + 自动门禁」。

## 资产清单（2026-12-08 基线）

| 层 | 规模 | 状态 |
|---|---|---|
| 语料库 `corpus/` | 15 正作、139 角色卡、23,148 句台词、5,040 舞台事件、1,308 条抽取事实、26,279 条向量 | v0.6，脚本可重跑 |
| 小镇模拟 `corpus/demo/` | 三层分工、动作词条 575 条、2,230 对关系、42+17 条事件、7 天模拟日志 | demo 阶段，逻辑已并入 play/ |
| 文字游戏 `play/` | 44 地点 / 104 子区域 / 230 物体 / 139 人物；211 项自检；ERA 风终端界面；exe 已打包 | v27，可玩竖切 |

## 当前批次

**B1 工程基线**（进行中）

- [x] git 仓库 + `.gitignore` + 基线提交 `v0.27.0-baseline`
- [x] `docs/` 五件套（本页 + ROADMAP/BACKLOG/DECISIONS/CHANGELOG）
- [x] README 拆分（README 只留设计说明，v1–v27 原文进 CHANGELOG）
- [x] 56 个调试日志归档到 `archive/logs/`
- [ ] B1 提交 + `v0.28.0` tag

## 已知 P0/P1

| ID | 问题 | 归属 |
|---|---|---|
| B-005 | `test_play.py` 依赖系统临时目录，受限环境直接崩 | B2 |
| B-006 | 存档无 `schema_version`，世界数据重生成后旧档不可读 | B3 |
| B-007 | `world.py` 82 KB / 1,700+ 行单类，改动牵全身 | B3 |
| B-010 | UI 只有一种宽度，80/100/120 下溢出靠手调 | B2 |
| B-011 | 无固定 seed 的 7 天黄金基线，回归靠肉眼 | B2 |

## 下一步

1. B2：`play/tests/` + `tools/gate.py` + `tools/golden.py` + `--trace/--replay`，把 211 项自检迁到 pytest。
2. B3：`play/core/` 拆分（travel/relations/events/objects/state）+ 存档 v1 迁移。
3. B4：自由玩法（无主线）+ 战斗系统 + 支线模板（AI 组装），见 ROADMAP M4。

## 约定

- 默认用**本地 Ollama**（`qwen3.5` 系列）跑模拟、生成、验证；云端 API 只在需要更强能力或对照测试时用。
- 一批只做 P0/P1；新想法入 BACKLOG，不插队。
