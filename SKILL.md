---
name: auto-fupan
description: 自动复盘：给一份杂乱数据表（xlsx/csv/json），自动降噪（相关性+置换检验筛有效字段）、按金字塔结构（一句话结论→六层论点→数据明细）整理成条理清楚的表格（默认 xlsx），可选加出 HTML / 长图 / Word / PPT。纯本地零依赖、不联网、产物可脱敏（--redact 对象换代号）。触发词：出复盘、自动复盘、做个复盘、复盘报告、数据复盘、周复盘、月复盘、季度复盘、这张表帮我整理一下、数据太乱帮我理清楚、把杂乱数据变成报告、降噪、金字塔结构化、出个表格复盘、这批数据哪里有问题、帮我看下这批数据、表格变报告、复盘出长图、复盘出网页版、复盘出PPT、复盘出Word、老板要看复盘。排除区：从网页后台自动抓数据不做（先自己导出表再丢进来）；改后台任何数据不做（纯只读分析）；纯算一个数不用出报告（直接算）；要盖章走印的正式公文格式不做（Word 版是数据报告不是公文）。
version: 1.0.0
author: auto-fupan contributors
license: MIT
---

# auto-fupan · 杂乱数据 → 金字塔复盘

定位一句话：把使用者给的一份杂乱数据表，自动降噪、自动结构化，变成「结论先行、层层有数」的复盘表格（默认）+ 可选网页/长图/Word/PPT。

## 30 秒速览

- 一条命令：`python scripts/run.py 数据表.xlsx` → 默认出 `复盘.xlsx`（金字塔总览页签打头）
- 主指标不用给：自动选，选完依据写进报告塔基，可用 `--metric` 推翻
- 高危门只有一个：产物要外发/公开前，先过脱敏（`--redact` 出代号版 + 人工扫一遍）

## 能力边界

| 能做 | 不能做（去哪） | 高危动作（须确认） |
|------|------|------|
| 吃 xlsx / csv / json 一份表，出五载体 | 从网页后台自动采集（自己导出表再拿来） | 对外发布产物（先 --redact + 人工脱敏复查） |
| 统计降噪：筛出与主指标真有关系的字段 | 替使用者判断业务对错（论点只报事实） | — |
| 金字塔结构化：塔尖结论 + 六层论点 + 数据明细 | 缺的数补 0 / 编数（一律标「缺」） | — |
| 对象名换代号出脱敏版 | 深度脱敏（人名/公司名/手机号全识别，需人工复查） | — |

## 核心流程（一条命令，五步内部走完）

```bash
# 默认：出表格
python scripts/run.py 数据表.xlsx --subject "XX业务10月"

# 五载体全出（png=长图，需要本机有 Chrome 和 Node）
python scripts/run.py 数据表.xlsx --formats xlsx,html,png,docx,pptx

# 脱敏版：对象名换代号，对照表落本地（别外发）
python scripts/run.py 数据表.xlsx --redact

# 常用参数
#   --metric 销售额        指定主指标（不给就自动选）
#   --baseline-period first|last|yoy|none   对比口径（默认 first 首期）
#   --object-col 门店 --date-col 月份        表头不规范时手动指两列
#   --sheet 2              xlsx 多页签时选哪个
```

内部分步（要控制细节或排查时才用，平时一条命令）：

```bash
python scripts/ingest.py 表.xlsx -o data/records.json --source "XX"   # 1 规整（列名一字不改）
python scripts/focus.py data/records.json --metric 销售额 -o data/focus.json   # 2 降噪
python scripts/diagnose.py data/records.json -o data/diagnosis.json --metric 销售额 --focus data/focus.json  # 3 诊断
python scripts/pyramid.py data/diagnosis.json -o data/pyramid.json    # 4 金字塔结构化（论点句唯一源）
python scripts/render_xlsx.py data/pyramid.json -o 复盘.xlsx          # 5 出稿（html/docx/pptx 同理）
node scripts/shot.mjs --html 复盘.html --out 复盘.png --width 1080    #   长图
```

### 什么时候会停下来找使用者（其余全自动）

1. 文件不存在 / 格式不支持（.doc .pdf 等）→ 明说，让使用者另存 xlsx/csv
2. 数值列全是常量或空值，选不出主指标 → 用 `--metric` 指定
3. 数据里确实没有指定的指标 → 列出可用指标让使用者挑
4. 长图缺 Chrome 或 Node → 明说缺什么，其余载体不受影响

## 金字塔结构（六层固定，缺数据的层留空标注，不硬凑）

| 层 | 看什么 | 论点句规矩 |
|---|---|---|
| 塔尖 | 一句话结论（主指标+变化+主因对象） | 带数字，先给答案 |
| 总量 | 指标本期多少、较基期变化 | 方向不明就写「方向不明」 |
| 结构 | 谁占大头、谁异常、集中度 | 前三占比 + 超额对象 |
| 趋势 | 按期走势、峰谷 | 首末期 + 最新环比 |
| 降噪 | 哪些字段有效、哪些不看、为什么 | 筛出/排除/仅参考三个数 |
| 问题 | P0/P1 清单 | 每条带数字和对象 |
| 动作 | 按影响排序 | 先动谁、能拿回多少 |

论点句**只在这里生成一份**（`pyramid.py`），四个载体共用，杜绝同一层两句话。

## 数据纪律（不许破）

1. 每个数字能答出「哪列算的」；答不出不写。
2. 缺数写「缺」，禁止补 0、禁止反推。
3. 列名一字不改、不合并、不同义归并（认不出的列保留原名）。
4. 比率类只在分子分母都在时才算。
5. 交付前回算：对象之和 = 总量。
6. 降噪是筛字段不是洗数据：列名包含匹配禁用（「流入金额」「流出金额」都含"金额"，包含匹配会并成一列）。

## 纪律可触线表

| 场景 | 上限 | 到顶后动作 |
|---|---|---|
| 自动选主指标 | 1 次，不追问 | 依据写进塔基，`--metric` 可推翻 |
| HTML 对象表 | 超 15 行后丢弃占比 <0.5% 的小对象 | 不影响 xlsx/Word（全量给） |
| PPT 每页容量 | 对象 11 行 / 字段 12 个 / 问题 6 条 / 动作 5 条 | 自动开「续 N」页 |
| 长图单张 | Chrome 16000 设备像素 | 自动分段成多张 `_p2.png` |
| 金字塔层数 | 固定 6 层 | 缺数据的层留空标注，不删不凑 |
| 中间产物 | 临时目录（默认） | 要留存用 `--keep 目录` |

## 诚实状态

- 主指标自动选中时，依据（词命中/覆盖率/eta²）写进塔基口径，标明可推翻。
- 指标方向判不出 → 不算超额，只陈述波动，明写「方向不明」。
- 降噪 weak 字段 → 明写「只作参考，不下结论」。
- 没基期 / 没时间列 / 缺因子列 → 写进「没算出来的」，不静默降级。
- 对象同对象多行且无时间列 → 不合并，报警提示补 `--date-col`。

## 预期管理

- 不做什么：不采集网页数据；不替人做业务判断（论点只报事实）；不保证结论正确（取决于源数据与口径，须自行核对）；不构成任何决策/财务/法律建议。
- 设计目标：杂乱表进来，条理清楚的复盘出去，每个数可回溯。
- 可验证指标：demo 双业务域（门店流水 + 供应商交期）跑通，预埋异常对象全部被抓出、随机噪声字段全部被判「仅参考/噪声」。

## 自检清单（证据制，交付前逐条贴证据）

□ 双业务域 demo 跑通 —— 贴两条命令的塔尖结论行
□ 预埋异常全抓出 —— 门店05（-48.1%）、供应商 H/C（+48.5%/+41.7%）
□ 噪声字段全拦下 —— 贴 focus 输出里 random 字段被判 weak/noise 的行
□ xlsx 读回 —— 页签名列表 + 金字塔总览层数=6
□ 长图实看 —— PNG 打开无乱码无溢出（贴尺寸）
□ `node --check shot.mjs` + 全部 py `py_compile` 通过
□ 对象之和=总量回算 —— 贴对账数字
□ 脱敏扫描 —— 包内 grep 品牌/公司/真实账户词 0 命中

## 参考文件索引

| 文件 | 什么时候读 |
|---|---|
| `references/pyramid-structure.md` | 改论点句/加层/改金字塔结构前 |
| `references/denoise-rules.md` | 改降噪算法、列识别、去重逻辑前（含踩坑） |
| `references/render-check.md` | 出稿后验收：多载体自检、口径自检、真机打开 |
| `references/publish-check.md` | 对外发布/打包前：脱敏三查、空目录复跑、zip 清点 |
| `demo/gen_demo.py` | 重造演示数据（固定种子，全代号） |
| `scripts/run.py` | 主入口；`--formats` / `--redact` / `--metric` 全参数 |
| `DISCLAIMER.md` / `LICENSE` | 免责与许可（MIT） |
| `CHANGELOG.md` | 每版改了什么 + 验收记录 |

## 文件清单（scripts/ 全员）

| 脚本 | 职责 |
|---|---|
| `scripts/run.py` | 编排主入口：一条命令走完五步 |
| `scripts/ingest.py` | 规整 → records.json（列名一字不改） |
| `scripts/focus.py` | 统计降噪 → focus.json（r / eta² / 置换检验） |
| `scripts/diagnose.py` | 诊断 → diagnosis.json（口径/超额/问题/动作） |
| `scripts/pyramid.py` | 金字塔结构化 → pyramid.json（论点句唯一源） |
| `scripts/xlsx_read.py` | 零依赖读 xlsx（sharedStrings/日期序列号/rels） |
| `scripts/metrics 配置` | 指标库 + 阈值 + 方向词表（改口径改这里；文件在 scripts/ 下，名带 .json 后缀） |
| `scripts/ooxml.py` | docx/pptx 公共件（转义/打包/统一取数） |
| `scripts/render_xlsx.py` | 表格出稿（默认载体，金字塔总览打头） |
| `scripts/render_html.py` | 网页出稿（单文件离线） |
| `scripts/render_docx.py` | Word 出稿（A4 横向） |
| `scripts/render_pptx.py` | PPT 出稿（16:9 一页一论点） |
| `scripts/shot.mjs` | html → 整页长图（本机 Chrome CDP，纯本地） |
