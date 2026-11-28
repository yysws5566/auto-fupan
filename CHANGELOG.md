# CHANGELOG · auto-fupan

## 1.0.0 · 2026-11-28 · 建包

### 这版做了什么

四包合流的通用自动复盘：
- **metric-diagnosis v2.4**：规整/降噪/诊断管线 + 纯标准库 OOXML 四载体渲染 + 「0 担责靠技术边界」的设计口径
- **review-report-html**：长图 shot.mjs（本机 Chrome CDP）+ 脱敏纪律（代号 + 固定种子）+ 免责结构
- **doc-multi-render**：「一份结构出多载体」的契约思路 + Office 产物真机验收方法

新增核心件：
- `scripts/pyramid.py`——金字塔结构化层。塔尖结论 + 六层论点（总量/结构/趋势/降噪/问题/动作）+ 塔基口径声明，论点句四载体唯一源
- `scripts/run.py`——全自动编排：主指标自动选（依据可推翻）、默认出表格、png 自动串 html、`--redact` 对象代号化
- `demo/gen_demo.py`——双业务域虚构数据（门店流水 + 供应商交期），固定种子全代号

对底座动的改动（其余脚本原样复用）：
- `ingest.py`：OBJECT_HINTS 补 供应商/SKU/商品/项目/区域/设备/品类/渠道/城市/省份/部门/团队（双域验证抓到的通用性缺口）
- `diagnose.py`：超额金额显示单位跟随指标单位（count 类不再显示「元」）
- 四个渲染器：吃 pyramid.json；xlsx 首页签换「金字塔总览」、html 加导读区+口径卡、docx 加导读表、pptx 加导读页且论点句统一取 pyramid（brief 模式保留）
- `run.py` 全链路子进程统一 PYTHONUTF8（Windows GBK 控制台炸 UnicodeEncodeError 的坑）

### 验收记录（2026-11-28 实跑）

| 项 | 结果 |
|---|---|
| `python -m py_compile` 全部 12 个 py | PASS |
| `node --check shot.mjs` | PASS |
| 双业务域全链路（xlsx,html,png,docx,pptx 五载体） | PASS：门店流水 + 供应商交期（--metric 逾期天数） |
| 预埋异常抓出 | 门店05 -48.1%（P0）；供应商 H +48.5%、C +41.7%（双 P0）——与埋点一致 |
| 噪声字段拦下 | 供应商域：评分/不良率/订单数/运输里程 4 个随机字段全判 weak「只作参考」；门店域：销售额_副本、手续费判 redundant（r=+1.00） |
| xlsx 读回 | 页签 = 金字塔总览/分对象/趋势/问题与动作/数据源/字段聚焦；总览 6 层论点非空 |
| 长图实看 | 1080×3002 px，六层论点/降噪表/趋势柱/口径声明全部正常渲染，无乱码无溢出 |
| docx/pptx 结构 | zip 完整；docx 含金字塔导读+口径；pptx 8 页，slide2=金字塔导读 |
| 真机 Office 打开验证 | **未做**（本机无真 Office；WPS COM 劫持风险）——诚实标注，见 render-check.md 的处理口径 |
| 脱敏扫描 | 包内无真实品牌/公司/账户词；demo 全代号+固定种子 |

### 已知边界

- `--redact` 只做对象名代号化，不识别人名/手机号，外发前需人工复查（DISCLAIMER 第 3 条已写明）
- Word/PPT 真机打开验证未做，发布后收到反馈再补
- PPT 论点句 brief 模式仍是渲染层内联生成（刻意保留的另一档措辞，非同义双源）
