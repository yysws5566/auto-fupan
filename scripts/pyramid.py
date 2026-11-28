# -*- coding: utf-8 -*-
"""pyramid.py · 金字塔结构化：diagnosis.json → pyramid.json

金字塔原则落地成数据结构，全载体（表格/HTML/Word/PPT/长图）共用这一份论点句，
不许各渲染器自己另写一套——同一层两句话，读者会以为口径不同。

结构：
    apex    塔尖：一句话结论 + 核心 KPI（先给答案）
    layers  论点层：六个固定层，每层一句带数字的论点句 + 一张表/一组条目
    base    塔基：数据源、口径声明、缺口（每个数字怎么来的）

论点句规矩（写死在这里，别的地方不许绕）：
    1. 一层一句话，必须带数字，不许写「表现较好」这类空话
    2. 只陈述算得出来的事实，不写「因为…所以…」的因果判断
    3. 方向不明就写「方向不明」，不算优劣

用法：
    python scripts/pyramid.py data/diagnosis.json -o data/pyramid.json \
        [--metric-note "主指标自动选中：消耗（名称命中常见业务词）"]
"""
import argparse
import datetime
import json
import os

LAYER_ORDER = [
    ("total", "总量", "指标本期多少、较基期变化"),
    ("objects", "结构", "谁占大头、谁异常、集中度"),
    ("trend", "趋势", "按期走势、峰谷、恶化期"),
    ("focus", "降噪", "哪些字段有效、哪些不看、为什么"),
    ("problems", "问题", "P0/P1 清单，每条带数字"),
    ("actions", "动作", "按影响排序，先动谁"),
]


def fmt_num(v, unit="money"):
    if v is None:
        return "—"
    if unit == "money":
        # 和渲染层同口径：过万折「万」，读起来不用数零
        return f"{v/10000:,.1f}万" if abs(v) >= 10000 else f"{v:,.1f}元"
    if unit == "rate":
        return f"{v*100:,.2f}%"
    if unit == "ratio":
        return f"{v:,.2f}"
    return f"{v:,.0f}"


def fmt_pct(v):
    return "—" if v is None else f"{v*100:+.1f}%"


def pct_abs(v):
    return fmt_pct(v).lstrip("+")


def verdict_total(D):
    """L1 总量：主指标值 + 变化 + 方向不明时的声明。"""
    m = D["meta"]
    ov = D["overall"]
    metric = m.get("metric_label") or m.get("metric") or "指标"
    unit = m.get("unit", "count")
    s = f"{metric} {fmt_num(ov.get('value'), unit)}"
    if ov.get("delta") is not None:
        s += f"，较{m.get('baseline_label') or '基期'} {fmt_num(ov.get('base'), unit)}，{fmt_pct(ov.get('delta'))}"
    if m.get("direction") == "either":
        s += "；指标方向判不出，只陈述不判优劣"
    return s


def verdict_objects(D):
    """L2 结构：集中度 + 异常对象。"""
    objs = D.get("objects") or []
    m = D["meta"]
    metric = m.get("metric_label") or m.get("metric") or "指标"
    if not objs:
        return "无对象数据"
    pos = [o for o in objs if (o.get("excess") or 0) > 0]
    by_share = sorted(objs, key=lambda o: -(o.get("share") or 0))
    top3 = by_share[:3]
    top3_share = sum((o.get("share") or 0) for o in top3)
    exc_name = {"lower_better": "超额", "higher_better": "缺口", "either": "异常"}.get(m.get("direction"), "异常")
    bits = []
    if len(by_share) >= 3:
        bits.append(f"前3个对象占 {pct_abs(top3_share)}")
    elif by_share:
        bits.append(f"最大对象「{by_share[0]['name']}」占 {pct_abs(by_share[0].get('share'))}")
    if pos:
        t = pos[0]
        tot = sum((o.get("excess") or 0) for o in pos)
        bits.append(f"{len(pos)} 个对象{exc_name}（最高 {t['name']} {fmt_num(t['excess'], m.get('unit', 'count'))}"
                    + (f"，占全部{exc_name} {pct_abs(t['excess']/tot)}" if tot else "") + "）")
    else:
        bits.append("未见超出应有水平的对象")
    return f"共 {len(objs)} 个对象：" + "；".join(bits)


def verdict_trend(D):
    """L3 趋势：首末 + 最新环比。"""
    trend = D.get("trend") or []
    if not trend:
        return "无时间列，只有截面对比"
    m = D["meta"]
    unit = m.get("unit", "count")
    first, last = trend[0], trend[-1]
    s = f"{first['period']} → {last['period']}：{fmt_num(first.get('value'), unit)} → {fmt_num(last.get('value'), unit)}"
    if len(trend) >= 2:
        a, b = trend[-2].get("value"), trend[-1].get("value")
        if a and b:
            s += f"，最新一期环比 {fmt_pct(b/a - 1)}"
    if len(trend) >= 3:
        vals = [(t.get("value"), t["period"]) for t in trend if t.get("value") is not None]
        if vals:
            hi = max(vals, key=lambda x: x[0])
            lo = min(vals, key=lambda x: x[0])
            s += f"；最高 {hi[1]}、最低 {lo[1]}"
    return s


def verdict_focus(D):
    """L4 降噪：字段筛选结果一句话。"""
    foc = D.get("focus") or {}
    fields = foc.get("fields") or []
    if not fields:
        return "无字段聚焦数据（数值字段不足）"
    c = foc.get("counts") or {}
    used = (c.get("target") or 0) + (c.get("signal") or 0)
    weak = c.get("weak") or 0
    skip = sum((c.get(k) or 0) for k in ("noise", "redundant", "drop_sparse", "drop_constant"))
    keep = [f["display"] for f in fields if f.get("verdict") in ("target", "signal")]
    nm = "、".join(keep[:3]) + ("…" if len(keep) > 3 else "")
    s = f"{len(fields)} 个字段筛出 {used} 个有效"
    if nm:
        s += f"（{nm}）"
    if skip:
        s += f"，{skip} 个无关或重复不看"
    if weak:
        s += f"，{weak} 个仅参考"
    s += "；列名保持原样"
    return s


def verdict_problems(D):
    """L5 问题。"""
    probs = D.get("problems") or []
    if not probs:
        return "未发现超阈值问题，按周盯环比即可"
    n0 = sum(1 for p in probs if p.get("level") == "P0")
    n1 = sum(1 for p in probs if p.get("level") != "P0")
    objs = D.get("objects") or []
    tot = sum((o.get("excess") or 0) for o in objs if (o.get("excess") or 0) > 0)
    s = f"{len(probs)} 条问题：P0 {n0} 条、其余 {n1} 条"
    if tot:
        s += f"，超额合计 {fmt_num(tot, D['meta'].get('unit', 'count'))}，先处理 P0 可覆盖大部分"
    return s


def verdict_actions(D):
    """L6 动作。"""
    acts = D.get("actions") or []
    if not acts:
        return "暂无动作建议"
    top = acts[0]
    s = f"{len(acts)} 个动作按影响排序，先动「{top.get('object') or '全局'}」"
    txt = (top.get("text") or top.get("title") or "").strip()
    if txt:
        # 动作原文自带「先动 X：」前缀，这里不重复一遍
        obj_name = top.get("object") or ""
        for pre in (f"先动 {obj_name}：", f"先动 {obj_name}:", "先动 "):
            if txt.startswith(pre):
                txt = txt[len(pre):]
                break
        head = txt.split("；")[0].split("。")[0]
        if len(head) > 42:
            head = head[:40] + "…"
        s += f"：{head}"
    return s


def build_calibers(D, metric_note=""):
    """塔基口径声明：读者要能核对每个数怎么算的。"""
    m = D.get("meta", {})
    base_label = m.get("baseline_label") or "基期"
    is_yoy = ("去年" in str(base_label)) or ("同期" in str(base_label))
    cmp_word = "同比" if is_yoy else "对比"
    cal = []
    if metric_note:
        cal.append(metric_note)
    cal.append(f"对比口径：{base_label}（报告用「{cmp_word}」一词，不是固定同比/环比）")
    cal.append("超额口径：按整体基期水平折算该对象应有值，再与实际值相减；已剔除大盘涨跌影响")
    cal.append("降噪口径：r=与主指标相关系数，eta²=区分对象能力；置换检验打乱 200 次，真实关系强过打乱结果才算有效信号")
    cal.append("缺数不补：没有的数写「缺」或「—」，不补 0、不反推")
    cal.append("列名不改：字段全程用原始列名，不合并、不同义归并")
    return cal


def main():
    ap = argparse.ArgumentParser(description="diagnosis.json → pyramid.json（金字塔结构化）")
    ap.add_argument("diag")
    ap.add_argument("-o", "--out", default="pyramid.json")
    ap.add_argument("--metric-note", default="", help="主指标怎么定的（自动选还是用户指定），写进塔基口径")
    args = ap.parse_args()

    D = json.load(open(args.diag, encoding="utf-8"))
    m = D.get("meta", {})

    builders = {
        "total": verdict_total, "objects": verdict_objects, "trend": verdict_trend,
        "focus": verdict_focus, "problems": verdict_problems, "actions": verdict_actions,
    }
    layers = []
    for lid, lname, lnote in LAYER_ORDER:
        verdict = builders[lid](D)
        has_data = {
            "total": True,
            "objects": bool(D.get("objects")),
            "trend": bool(D.get("trend")),
            "focus": bool((D.get("focus") or {}).get("fields")),
            "problems": bool(D.get("problems")),
            "actions": bool(D.get("actions")),
        }[lid]
        layers.append({"id": lid, "name": lname, "note": lnote,
                       "verdict": verdict, "has_data": has_data})

    P = dict(D)  # diagnosis 的内容全保留，渲染层的既有取数逻辑不动
    P["pyramid"] = {
        "apex": {
            "conclusion": D.get("one_line") or "",
            "title": m.get("title") or "",
            "subject": m.get("subject") or "",
        },
        "layers": layers,
        "calibers": build_calibers(D, args.metric_note),
        "generated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
    }

    os.makedirs(os.path.dirname(os.path.abspath(args.out)) or ".", exist_ok=True)
    json.dump(P, open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    print("金字塔结构化完成：")
    print(f"  塔尖：{P['pyramid']['apex']['conclusion'][:80]}{'…' if len(P['pyramid']['apex']['conclusion']) > 80 else ''}")
    for ly in layers:
        mark = "" if ly["has_data"] else "（缺数据，层保留但表空）"
        print(f"  [{ly['name']}] {ly['verdict'][:60]}{'…' if len(ly['verdict']) > 60 else ''}{mark}")
    print(f"  口径 {len(P['pyramid']['calibers'])} 条 → {os.path.abspath(args.out)}")


if __name__ == "__main__":
    main()
