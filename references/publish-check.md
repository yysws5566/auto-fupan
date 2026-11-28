# 对外发布自检（打包/上传前逐条过）

公开分发的包，收件人机器上什么依赖都没有、什么后台都不认识。发布前按顺序走，每步都要看到输出。

## 一、脱敏三查（源目录 → zip 内容 → 解压后）

只扫源目录不够：改名漏掉的副本、示例产物里的对象名、脚本注释里的业务词都会跟着 zip 走。扫三遍：

```bash
# 1 源目录（词表按自己真实业务换）
grep -ril "真实品牌\|真实公司\|内部系统\|真实账户" . --include="*.py" --include="*.mjs" --include="*.md" --include="*.json" --include="*.html"

# 2 zip 内容（打包后再扫，防漏文件）
python - <<'PY'
import zipfile
WORDS = ['真实品牌', '内部系统', '真实账户']
z = zipfile.ZipFile('auto-fupan-1.0.0.zip')
hits = {}
for n in z.namelist():
    if n.endswith(('.py', '.mjs', '.md', '.json', '.html')):
        t = z.read(n).decode('utf-8', 'ignore')
        for w in WORDS:
            if w in t: hits.setdefault(w, []).append(n)
print(hits or '无命中')
PY

# 3 解压后肉眼看 demo 产物一遍（图里有文字，改了数据不重出图等于没改）
```

判断口径：
- **身份信息**（品牌、公司、账户名、内部域名）→ 必须 0 命中。
- **行业通用字段名**（advid 这类）→ 可以留，留了在发布说明里说一句。

演示数据的合格线：**任何人拿到包，看不出这是什么行业、什么客户、什么策略**。对象名用代号，数值用固定种子随机（固定种子便于复现对照）。

## 二、空目录复跑（抓只在别人机器上炸的 bug）

```bash
# 解压到全新空目录，用包内 demo 跑完整链路
python scripts/run.py demo/shop-flow.xlsx --subject "演示" --formats xlsx,html --out out/sub/t1
python scripts/run.py demo/supplier-leadtime.xlsx --metric 逾期天数 --subject "演示" --formats xlsx,html --out out/sub/t2
```

必须验证：
- 输出到**不存在的多级子目录**能自动创建；
- 全程只用标准库（临时 `python -c "import openpyxl"` 失败也不该断）；
- 双业务域都出全产物（同域跑通两遍只算拟合，不算通用）。

## 三、zip 里必须有什么、必须没什么

必须有：
- `README.md` / `SKILL.md` / `DISCLAIMER.md` / `LICENSE` / `CHANGELOG.md`
- `references/`（pyramid-structure / denoise-rules / render-check / publish-check）
- `scripts/` 全部 + `demo/`（gen_demo.py + 两个 xlsx + out/ 示例产物）
- 条目名用 `/` 分隔、不以 `/` 开头、不含 `..`、**不用中文文件名**（部分解压工具对非 ASCII 条目名乱码）

必须没有：
- `__pycache__` / `*.pyc` / `.git` / `*.bak`
- 中间产物：`records.json` `focus.json` `diagnosis.json` `pyramid.json` `*.map.json`
- 任何真实业务数据

排除用白名单式遍历，别 `zip -r` 一把梭。压完开包验证条目名再交付。

## 四、发布物口径（回复里要报的）

发布时不只说「已打包」，要报：zip 路径 + 文件数 + 大小 + 敏感词扫描结果（0 命中）+ 空目录复跑结果（双域通过）。

## 五、「0 担责」的边界（对外话术，别含糊）

能给的真话：
- 主体纯本地、零依赖、不联网、不存凭证；凭证类列读表即剔；`--redact` 提供代号化。
- 许可 MIT + 免责声明齐全（无担保、不构成建议、责任限制）。

**不能承诺的**：替使用者承担其使用行为的法律责任。责任判的是「数据是怎么来的、有没有权用」，跟工具有没有加闸是两回事。被问「0 担责」时先说清这条边界再给方案——含糊答应反而害人。
