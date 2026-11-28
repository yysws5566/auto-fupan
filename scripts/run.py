# -*- coding: utf-8 -*-
"""auto-fupan 主入口：给一份杂乱数据表，出金字塔结构的复盘产物。

    python scripts/run.py 数据表.xlsx                          # 默认出 复盘表格（xlsx）
    python scripts/run.py 数据表.xlsx --formats html,png       # 加出网页版和长图
    python scripts/run.py 数据表.xlsx --formats xlsx,html,png,docx,pptx --redact

全自动：不问口径。主指标没给就自动选，选完的依据写进报告塔基，可推翻（--metric 换）。
五步：读表规整（ingest）→ 选主指标 → 统计降噪（focus）→ 诊断（diagnose）→
金字塔结构化（pyramid）→ 出稿（表格默认 / html / 长图 / word / ppt）。

不管数据怎么来的：后台导出、接口落盘、同事给的 xlsx/csv/json 都行，本工具不联网。
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

# Windows 控制台默认 GBK：中文/替换符会直接 UnicodeEncodeError，统一按 UTF-8 出
for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

# 自动选主指标时的加分词：名称命中说明它是业务主干指标（钱或量），比过程量更值得当复盘主线
BACKBONE_WORDS = ("消耗", "成交金额", "成交额", "销售额", "收入", "营收", "流入金额", "流水",
                  "gmv", "revenue", "amount_in", "inflow", "订单", "order", "销量")
DIRECTION_WORDS = ("消耗", "成本", "花费", "退款", "支出", "流出", "成交", "收入", "订单", "销量",
                   "流量", "曝光", "点击", "转化", "余额", "回款", "流入", "销售额", "毛利")


def sh(args, nice=None):
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    out = (r.stdout or "").strip()
    err = (r.stderr or "").strip()
    if r.returncode != 0:
        print(out)
        print(err)
        raise SystemExit(f"失败：{os.path.basename(args[0])} 退出码 {r.returncode}")
    for line in out.splitlines():
        if line.strip():
            print("  " + line.strip())
    return out


def pick_auto_metric(records_path):
    """全自动选主指标：名称命中主干词 > 覆盖率 > 区分对象能力。选完必须交代依据。"""
    from focus import eta_squared  # 复用同一个统计实现，别写第二份

    data = json.load(open(records_path, encoding="utf-8"))
    rows, fields = data["rows"], data.get("fields") or []
    cands = [f["name"] for f in fields if not f.get("is_base")]
    if not cands:
        raise SystemExit("这份数据没有可当主指标的数值列，检查表或用 --metric 指定")

    best, best_score, best_why = None, -1.0, ""
    total = len(rows) or 1
    for name in cands:
        vals = [r.get(name) for r in rows if isinstance(r.get(name), (int, float))]
        if len(set(vals)) <= 1:
            continue
        cover = len(vals) / total
        eta = eta_squared(rows, name) or 0.0
        low = name.lower()
        score = cover * 4 + eta * 3
        why = [f"覆盖率 {cover:.0%}", f"区分对象 eta²={eta:.2f}"]
        if any(w in low for w in BACKBONE_WORDS):
            score += 10
            why.insert(0, "名称命中常见业务主干指标词")
        elif any(w in low for w in DIRECTION_WORDS):
            score += 3
        if score > best_score:
            best, best_score, best_why = name, score, "、".join(why)
    if best is None:
        raise SystemExit("数值列全是常量或空值，选不出主指标，用 --metric 指定")
    note = f"主指标自动选中「{best.replace('__base', '')}」（依据：{best_why}）；要换用 --metric 指定"
    return best, note


def redact_records(records_path, map_out):
    """对象名换成代号（对象01…），对照表写本地 map 文件——对照表是钥匙，别跟着产物外发。"""
    data = json.load(open(records_path, encoding="utf-8"))
    objs = sorted({r["object"] for r in data["rows"] if r.get("object")})
    mapping = {o: f"对象{i+1:02d}" for i, o in enumerate(objs)}
    for r in data["rows"]:
        r["object"] = mapping.get(r["object"], r["object"])
    data["objects"] = [mapping.get(o, o) for o in data.get("objects", [])]
    json.dump(data, open(records_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(mapping, open(map_out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"  已脱敏：{len(mapping)} 个对象名换成代号，对照表在 {map_out}（别外发）")


def main():
    ap = argparse.ArgumentParser(description="给一份杂乱数据表，出金字塔结构的复盘（表格默认，四载体可选）")
    ap.add_argument("source", help="数据表：.xlsx / .csv / .json")
    ap.add_argument("--metric", default="", help="主指标（不给就自动选，依据写进报告）")
    ap.add_argument("--subject", default="", help="这份数据是什么，出现在报告标题里")
    ap.add_argument("--out", default="", help="输出路径（默认=数据表同名，扩展名按格式换）")
    ap.add_argument("--formats", default="xlsx", help="出稿格式逗号分隔：xlsx(默认) / html / png(长图) / docx / pptx")
    ap.add_argument("--object-col", default="", help="对象列（账户/门店/SKU/供应商/项目/区域/设备…），不给就自动识别")
    ap.add_argument("--date-col", default="", help="时间列，不给就自动识别")
    ap.add_argument("--baseline-period", default="first", choices=["first", "last", "yoy", "none"],
                    help="对比口径：first 首期（默认）/ last 上一期 / yoy 去年同期 / none 不对比")
    ap.add_argument("--sheet", default="", help="xlsx 用第几个页签（序号或名称），默认第一个")
    ap.add_argument("--redact", action="store_true", help="对象名换成代号出脱敏版（对照表单独落本地）")
    ap.add_argument("--headline-mode", default="full", choices=["full", "brief"],
                    help="PPT 论点句：full 带数字（默认）/ brief 只给结论")
    ap.add_argument("--keep", default="", help="保留中间产物的目录（默认用临时目录）")
    args = ap.parse_args()

    src = os.path.abspath(args.source)
    if not os.path.exists(src):
        raise SystemExit(f"找不到文件：{src}")

    fmts = [x.strip().lower() for x in args.formats.split(",") if x.strip()]
    for f in fmts:
        if f not in ("xlsx", "excel", "html", "htm", "png", "docx", "word", "pptx", "ppt"):
            print(f"  （跳过不支持的格式：{f}，支持 xlsx / html / png / docx / pptx）")
    fmts = [f for f in fmts if f in ("xlsx", "excel", "html", "htm", "png", "docx", "word", "pptx", "ppt")]
    if not fmts:
        raise SystemExit("没有可用的输出格式")
    # 长图依赖网页版：要 png 就必须先出 html
    need_html = "html" in fmts or "htm" in fmts or "png" in fmts

    workdir = args.keep or tempfile.mkdtemp(prefix="af_")
    os.makedirs(workdir, exist_ok=True)
    records = os.path.join(workdir, "records.json")
    focus = os.path.join(workdir, "focus.json")
    diagnosis = os.path.join(workdir, "diagnosis.json")
    pyramid = os.path.join(workdir, "pyramid.json")

    subject = args.subject or os.path.splitext(os.path.basename(src))[0]
    base = os.path.splitext(args.out or src)[0]

    print(f"[1/6] 读表规整：{os.path.basename(src)}")
    iargs = [sys.executable, os.path.join(HERE, "ingest.py"), src, "-o", records, "--source", subject]
    if args.object_col:
        iargs += ["--object-col", args.object_col]
    if args.date_col:
        iargs += ["--date-col", args.date_col]
    if args.sheet:
        iargs += ["--sheet", args.sheet]
    sh(iargs)

    if args.redact:
        redact_records(records, base + ".map.json")

    metric_note = ""
    if args.metric:
        metric, metric_note = args.metric, f"主指标由使用者指定：{args.metric}"
    else:
        metric, metric_note = pick_auto_metric(records)
        print(f"  {metric_note}")

    print(f"[2/6] 字段降噪：{metric}")
    sh([sys.executable, os.path.join(HERE, "focus.py"), records, "--metric", metric, "-o", focus])

    print(f"[3/6] 诊断：{metric}")
    sh([sys.executable, os.path.join(HERE, "diagnose.py"), records, "-o", diagnosis,
        "--metric", metric, "--subject", subject, "--baseline-period", args.baseline_period,
        "--focus", focus])

    print("[4/6] 金字塔结构化")
    sh([sys.executable, os.path.join(HERE, "pyramid.py"), diagnosis, "-o", pyramid,
        "--metric-note", metric_note])

    print("[5/6] 出稿")
    produced = []
    html_path = base + ".html"
    for f in fmts:
        if f in ("xlsx", "excel"):
            p = base + ".xlsx"
            sh([sys.executable, os.path.join(HERE, "render_xlsx.py"), pyramid, "-o", p])
            produced.append(p)
        elif f in ("docx", "word"):
            p = base + ".docx"
            sh([sys.executable, os.path.join(HERE, "render_docx.py"), pyramid, "-o", p])
            produced.append(p)
        elif f in ("pptx", "ppt"):
            p = base + ".pptx"
            sh([sys.executable, os.path.join(HERE, "render_pptx.py"), pyramid, "-o", p,
                "--headline-mode", args.headline_mode])
            produced.append(p)
    if need_html:
        sh([sys.executable, os.path.join(HERE, "render_html.py"), pyramid, "-o", html_path])
        if "html" in fmts or "htm" in fmts:
            produced.append(html_path)

    if "png" in fmts:
        print("[6/6] 长图（本机 Chrome 截图，纯本地）")
        p = base + ".png"
        sh(["node", os.path.join(HERE, "shot.mjs"), "--html", html_path, "--out", p, "--width", "1080"])
        produced.append(p)
    else:
        print("[6/6] 完成")

    print("")
    print("产出：")
    for p in produced:
        print("  " + os.path.abspath(p))
    if args.redact:
        print(f"  脱敏对照表（本地钥匙，别外发）：{base}.map.json")
    if not args.keep:
        print(f"中间产物在 {workdir}（看完可删）")


if __name__ == "__main__":
    main()
