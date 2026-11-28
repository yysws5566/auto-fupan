# -*- coding: utf-8 -*-
"""
diagnose.py · 诊断：records.json → diagnosis.json（总数据 → 分数据 → 比对问题 → 解决方法）

用法：
  python scripts/diagnose.py data/records.json -o data/diagnosis.json --metric CPA
  python scripts/diagnose.py data/records.json --metric 消耗 --threshold 0.2 --title "某业务本月指标异常"
  python scripts/diagnose.py data/records.json --list      # 看这份数据能诊断哪些指标
"""
import argparse
import datetime
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

DERIVED = {
    "CPA":   ("消耗", "订单", "money", "lower_better", 1),
    "ROI":   ("成交金额", "消耗", "ratio", "higher_better", 1),
    "CPM":   ("消耗", "曝光", "money", "lower_better", 1000),
    "CTR":   ("点击", "曝光", "rate", "higher_better", 1),
    "CVR":   ("订单", "点击", "rate", "higher_better", 1),
    "CPC":   ("消耗", "点击", "money", "lower_better", 1),
    "客单价": ("成交金额", "订单", "money", "higher_better", 1),
}
FACTORS = {  # 指标 -> [(因子, 分子, 分母, 方向)]  方向 +1 表示因子涨 → 指标涨
    "CPA": [("CPM", "消耗", "曝光", +1, 1000), ("CTR", "点击", "曝光", -1, 1), ("CVR", "订单", "点击", -1, 1)],
    "ROI": [("客单价", "成交金额", "订单", +1, 1), ("CVR", "订单", "点击", +1, 1), ("CPC", "消耗", "点击", -1, 1)],
}


def load_metrics_cfg():
    p = os.path.join(HERE, "metrics.json")
    if os.path.exists(p):
        return json.load(open(p, encoding="utf-8"))
    return {"thresholds": {"yoy_bad": 0.3, "mom_bad": 0.3, "concentration_share": 0.5,
                           "contribution_alert": 0.3, "min_object_value_share": 0.01}}


def safe_div(a, b):
    if b in (None, 0) or a is None:
        return None
    return a / b


def pct(v):
    return None if v is None else round(v * 100, 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("records")
    ap.add_argument("-o", "--out", default="diagnosis.json")
    ap.add_argument("--metric", default="")
    ap.add_argument("--subject", default="", help="诊断对象集合的名字，如「品牌 24 户」")
    ap.add_argument("--title", default="")
    ap.add_argument("--threshold", type=float, default=None, help="恶化阈值，默认读 metrics.json")
    ap.add_argument("--baseline-label", default="", help="基期叫什么，如「去年」/「上月」")
    ap.add_argument("--direction", default="auto", choices=["auto", "lower_better", "higher_better", "either"],
                    help="指标方向：越低越好/越高越好/两边异常都算；auto 按名字猜，猜不出按两边异常")
    ap.add_argument("--baseline-period", default="prev", choices=["prev", "first", "yoy", "none"],
                    help="没有基期列时拿哪一期当基期：prev=上一期（默认），first=首期（看长周期）")
    ap.add_argument("--focus", default="", help="focus.py 产物：字段聚焦结果，会写进报告")
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args()

    cfg = load_metrics_cfg()
    global DERIVED, FACTORS
    dcfg = cfg.get("derived", {})
    if dcfg:
        DERIVED = {k: (v["num"], v["den"], v["unit"], v["direction"], v.get("mult", 1)) for k, v in dcfg.items()}
    fcfg = cfg.get("factors", {})
    if fcfg:
        FACTORS = {k: [(x["name"], x["num"], x["den"], x["sign"], x.get("mult", 1)) for x in v] for k, v in fcfg.items()}
    th = dict(cfg.get("thresholds", {}))
    if args.threshold is not None:
        th["yoy_bad"] = args.threshold

    D = json.load(open(args.records, encoding="utf-8"))
    rows, meta = D["rows"], D["meta"]
    metrics = set(D.get("metrics", []))

    if args.list:
        print(f"数据：{meta.get('clean_rows')} 行 / {meta.get('objects')} 个对象 / 时间 {meta.get('periods')}")
        print(f"原始指标：{', '.join(sorted(metrics))}")
        avail = []
        for name, (num_c, den_c, unit, direction, mult) in DERIVED.items():
            if num_c in metrics and den_c in metrics:
                avail.append(f"{name}（{num_c}/{den_c}）")
        print(f"可派生：{', '.join(avail) if avail else '无（缺分子或分母）'}")
        return

    metric = args.metric
    if not metric:
        raise SystemExit("必须给 --metric，先跑 --list 看能诊断哪些")

    # 用户说的是人话（"花费"、"cpa"、"流入金额"）→ 自动对到数据里的列
    ZH2EN = {
        "流入": ["in", "inflow", "income", "credit", "receive"], "收入": ["income", "revenue", "in"],
        "流出": ["out", "outflow", "expense", "debit", "pay"], "支出": ["expense", "out", "pay"],
        "余额": ["balance", "remain"], "差额": ["diff", "variance", "gap"], "差异": ["diff", "variance"],
        "金额": ["amount", "amt", "money"], "数量": ["qty", "count", "num"], "笔数": ["count", "num"],
        "消耗": ["cost", "spend", "fee"], "花费": ["cost", "spend", "fee"], "成本": ["cost", "spend"],
        "订单": ["order"], "销量": ["sales", "qty"], "曝光": ["show", "impression", "pv"],
        "点击": ["click"], "转化": ["convert", "cvr"], "退款": ["refund"], "利润": ["profit", "margin"],
        "流水": ["flow", "turnover"], "库存": ["stock", "inventory"], "单价": ["price", "unit"],
    }

    def resolve_metric(name, metrics, derived):
        name_s = str(name).strip()
        if name_s in derived or name_s in metrics:
            return name_s
        low = name_s.lower()
        for d in derived:
            if d.lower() == low:
                return d
        for m in metrics:
            if str(m).lower() == low:
                return m
        # 词典打分：中文词 → 英文 token，看哪个列名命中最多
        tokens = []
        for zh, ens in ZH2EN.items():
            if zh in name_s:
                tokens += ens
        best, best_s = None, 0
        for m in list(metrics) + list(derived):
            ml = str(m).lower()
            sc = 0
            if low and low in ml:
                sc += 6
            if ml and ml in low:
                sc += 5
            for tk in tokens:
                if tk in ml:
                    sc += 3
            if sc > best_s:
                best, best_s = m, sc
        if best and best_s >= 5:
            return best
        return None

    resolved = resolve_metric(metric, metrics, DERIVED)
    if resolved is None:
        avail = ", ".join(sorted(metrics)) or "（无）"
        raise SystemExit(f"数据里没有指标「{metric}」。可用原始指标：{avail}；可派生：{', '.join(DERIVED)}")
    if resolved != metric:
        print(f"  （指标：{metric} → {resolved}）")
    metric = resolved

    is_derived = metric in DERIVED
    # 读者看到的是中文指标名，不是数据库字段名
    metric_label = getattr(args, "metric", "") or metric
    metric_disp = metric_label

    if is_derived:
        num_c, den_c, unit, direction, mult = DERIVED[metric]
        if num_c not in metrics or den_c not in metrics:
            raise SystemExit(f"{metric} 需要 {num_c} 和 {den_c} 两列，数据里缺")
    else:
        if metric not in metrics:
            raise SystemExit(f"数据里没有指标「{metric}」，先跑 --list")

        # 方向别按「金额」一刀切：成本类越低越好，收入/流量类越高越好
        LOWER_WORDS = ("消耗", "成本", "花费", "cpa", "cpm", "cpc", "退款", "差异", "差额", "损耗", "费用率",
                       "流出", "支出", "应付", "逾期", "欠款", "投诉")
        HIGHER_WORDS = ("成交", "收入", "gmv", "订单", "销量", "流量", "曝光", "点击", "转化", "余额", "回款",
                        "流入", "入账", "进账", "营收", "销售额", "毛利", "产量", "提货")
        mk = str(metric).lower()
        # 英文列名精确判方向（"amount_in" 这类关键词匹配不出来）
        EXACT_DIR = {
            "amount_in": "higher_better", "inflow": "higher_better", "income": "higher_better",
            "revenue": "higher_better", "balance": "higher_better", "receivable": "higher_better",
            "amount_out": "lower_better", "outflow": "lower_better", "expense": "lower_better",
            "cost": "lower_better", "spend": "lower_better", "fee": "lower_better",
            "balance_diff": "lower_better", "diff": "lower_better", "variance": "lower_better",
            "refund": "lower_better", "refund_rate": "lower_better",
        }
        if args.direction != "auto":
            direction = args.direction
        elif mk in EXACT_DIR:
            direction = EXACT_DIR[mk]
        elif any(w in mk for w in LOWER_WORDS):
            direction = "lower_better"
        elif any(w in mk for w in HIGHER_WORDS):
            direction = "higher_better"
        else:
            direction = "either"
        unit = "money" if any(k in mk for k in ("消耗", "金额", "成本", "退款", "差额", "差异", "费用", "收入", "回款",
                                                 "amount", "balance", "flow", "price", "revenue", "cost", "spend")) else "count"

    def value_of(row, base=False):
        s = "__base" if base else ""
        if is_derived:
            r = safe_div(row.get(num_c + s), row.get(den_c + s))
            return r * mult if r is not None else None
        return row.get(metric + s)

    def total_of(sub_rows, base=False):
        s = "__base" if base else ""
        if is_derived:
            r = safe_div(sum(r.get(num_c + s) or 0 for r in sub_rows), sum(r.get(den_c + s) or 0 for r in sub_rows))
            return r * mult if r is not None else None
        return sum(r.get(metric + s) or 0 for r in sub_rows)

    # ---------- 没有基期列时：拿上一期当基期（环比模式）----------
    all_periods = sorted({r["period"] for r in rows if r.get("period")})
    raw_rows = rows          # 趋势用全量，对象/总量用「最近一期」
    has_base_col = any((f"{k}__base" in r) for r in rows for k in (metrics if not is_derived else [num_c, den_c]))
    mode = "yoy" if has_base_col else "snapshot"
    if args.baseline_period == "yoy" and not has_base_col:
        raise SystemExit("yoy 需要表里带去年同期列（如「消耗_去年」「流入金额_上年同期」），当前没有。改用 prev / first，或把去年同期列一起导出")
    if not has_base_col and len(all_periods) >= 2 and args.baseline_period != "none":
        p_last = all_periods[-1]
        p_prev = all_periods[0] if args.baseline_period == "first" else all_periods[-2]
        if p_prev == p_last and len(all_periods) >= 2:
            p_prev = all_periods[-2]
        mcols = [num_c, den_c] if is_derived else [metric]
        agg = {}
        for r in rows:
            if r.get("period") != p_prev:
                continue
            a = agg.setdefault(r["object"], {})
            for m in mcols:
                if m:
                    a[m] = (a.get(m) or 0) + (r.get(m) or 0)
        keep = [r for r in rows if r.get("period") == p_last]
        for r in keep:
            a = agg.get(r["object"], {})
            for m in mcols:
                if m and m in a:
                    r[m + "__base"] = a[m]
        rows = keep
        mode = "mom"
        if not args.baseline_label:
            bp = getattr(args, "baseline_period", "prev")
            args.baseline_label = f"首期({p_prev})" if bp == "first" else f"上期({p_prev})"
    periods = all_periods

    has_base = any((f"{k}__base" in r) for r in rows for k in (metrics if not is_derived else [num_c, den_c]))
    base_label = args.baseline_label or "基期"

    CMP = "同比" if ("去年" in str(base_label) or "同期" in str(base_label)) else "对比"
    # ---------- 总数据 ----------
    total = total_of(rows)
    total_base = total_of(rows, True) if has_base else None
    delta = (total / total_base - 1) if (total is not None and total_base) else None

    kpis = []
    def add_kpi(label, v, b, u):
        d = (v / b - 1) if (v is not None and b) else None
        # 主指标显示中文名，分子/分母等辅助指标保留原名
        label = metric_disp if label == metric else label
        kpis.append({"label": label, "value": v, "base": b, "delta": d, "unit": u})
    if is_derived:
        add_kpi(metric, total, total_base, unit)
        add_kpi(num_c, sum(r.get(num_c) or 0 for r in rows), sum(r.get(num_c + "__base") or 0 for r in rows) if has_base else None, "money")
        add_kpi(den_c, sum(r.get(den_c) or 0 for r in rows), sum(r.get(den_c + "__base") or 0 for r in rows) if has_base else None, "count")
    else:
        add_kpi(metric, total, total_base, unit)

    # ---------- 分数据：按对象 ----------
    by_obj = {}
    for r in rows:
        by_obj.setdefault(r["object"], []).append(r)
    objs = []
    for name, rs in by_obj.items():
        v = total_of(rs)
        b = total_of(rs, True) if has_base else None
        is_new = (b is None) or (b == 0)
        if is_derived:
            num_obj = sum(r.get(num_c) or 0 for r in rs)
            den_obj = sum(r.get(den_c) or 0 for r in rs)
            raw_num = num_obj
        else:
            num_obj = sum(r.get(metric) or 0 for r in rs)
            den_obj = None
            raw_num = num_obj
        objs.append({
            "name": name,
            "value": v,
            "base": None if is_new else b,
            "delta": (v / b - 1) if (v is not None and b) else None,
            "share": None,
            "raw_num": raw_num,
            "is_new": is_new,
            "_num": num_obj, "_den": den_obj,
        })
    total_raw = sum(o["raw_num"] for o in objs) or 1
    total_excess = 0.0
    ratio_all = (total / total_base) if (total and total_base) else 1.0   # 整体本期/基期
    for o in objs:
        o["share"] = o["raw_num"] / total_raw
        # 超额：成本类看「多花了多少」，收益类看「少挣了多少」
        # 口径：按整体基期水平折算该对象本该是多少，剔除大盘涨跌后再算差额
        if has_base and total_base and not o["is_new"]:
            if is_derived:
                expect = (o["_den"] or 0) * total_base
                actual = (o["_num"] or 0)
            else:
                expect = (o["base"] or 0) * ratio_all
                actual = (o["_num"] or 0)
            o["gap_abs"] = (o["_num"] or 0) - (o["base"] or 0)   # 相对自己基期的绝对变化
            if direction == "lower_better":
                o["excess"] = actual - expect
            elif direction == "higher_better":
                o["excess"] = expect - actual
            else:
                # 方向不明（不知道越高越好还是越低越好）：不算超额，免得把「多挣了」当成问题
                o["excess"] = None
            if (o["excess"] or 0) > 0:
                total_excess += o["excess"]
            o["contrib"] = None  # 用 excess_share 更准，contrib 留给消耗增量参考
        else:
            o["excess"] = None
            o["contrib"] = None
    for o in objs:
        o["excess_share"] = (o["excess"] / total_excess) if (o["excess"] and total_excess) else None
    for o in objs:
        o["is_stopped"] = (o["value"] is None) and (o["base"] not in (None, 0))
    # 排序：有超额成本的按金额降序在前，其次新户，最后是没超额的
    objs.sort(key=lambda x: (
        0 if (x.get("excess") or 0) > 0 else (1 if x["is_new"] else 2),
        -((x.get("excess") or 0) if (x.get("excess") or 0) > 0 else (x["value"] or 0)),
    ))

    # ---------- 分数据：趋势 ----------
    trend = []
    for p in all_periods:
        rs = [r for r in raw_rows if r.get("period") == p]
        if not rs:
            continue
        trend.append({"period": p, "value": total_of(rs), "base": total_of(rs, True) if has_base_col else None})

    # ---------- 因子拆解 ----------
    decompose = None
    if metric in FACTORS and has_base:
        facs = []
        for fname, fn, fd, sign, mult in FACTORS[metric]:
            v1, v0 = safe_div(sum(r.get(fn) or 0 for r in rows) * mult, sum(r.get(fd) or 0 for r in rows)), \
                     safe_div(sum(r.get(fn + "__base") or 0 for r in rows) * mult, sum(r.get(fd + "__base") or 0 for r in rows))
            if v1 and v0 and v1 > 0 and v0 > 0:
                d = v1 / v0 - 1
                facs.append({"name": fname, "value": v1, "base": v0, "delta": d,
                             "log": math.log(v1 / v0) * sign, "unit": "count"})
        if facs and total and total_base and total > 0 and total_base > 0:
            dlog = math.log(total / total_base)
            for f in facs:
                f["contrib"] = (f["log"] / dlog) if abs(dlog) > 1e-9 else None
            facs.sort(key=lambda x: -(x["log"]))  # 把「往上推」的因子排前
            decompose = {"formula": cfg.get("derived", {}).get(metric, {}).get("formula", ""), "factors": facs}

    # ---------- 比对问题 ----------
    problems, actions = [], []
    worse = (lambda d: d is not None and d > th["yoy_bad"]) if direction == "lower_better" \
        else (lambda d: d is not None and d < -th["yoy_bad"])

    if delta is not None and worse(delta):
        problems.append({"level": "P0", "object": "全局",
                         "title": f"{metric_disp} {CMP}{'上涨' if direction == 'lower_better' else ('下滑' if direction == 'higher_better' else '变动')} {abs(pct(delta))}%，超过阈值 {int(th['yoy_bad']*100)}%",
                         "evidence": [f"{metric_disp} {fmt_num(total, unit)}（{base_label} {fmt_num(total_base, unit)}）"],
                         "anchor": meta.get("anchor", "")})

    excess_label = {"lower_better": "超额成本", "higher_better": "收益缺口", "either": "异常金额"}.get(direction, "超额成本")
    new_objs = [o for o in objs if o["is_new"] and (o["share"] or 0) >= th["min_object_value_share"]]
    bad_objs = [o for o in objs if (not o["is_new"]) and worse(o["delta"]) and (o["share"] or 0) >= th["min_object_value_share"]]
    # 排序按「超额成本」：按整体基期指标算这户本该花多少，实际花了多少，多花的部分才是它该背的责任
    bad_objs.sort(key=lambda o: -(o["excess"] or 0))
    for i, o in enumerate(bad_objs[:5]):
        lvl = "P0" if (i < 2 and (o["excess"] or 0) > 0) or (o["excess_share"] or 0) >= 0.5 else "P1"
        ev = [f"{metric_disp} {fmt_num(o['value'], unit)}（{base_label} {fmt_num(o['base'], unit)}），{CMP} {fmt_num_pct(o['delta'])}",
              f"占整体 {pct_abs(o['share'])}"]
        if o["excess"] is not None:
            gap_txt = f"，自身较基期 {fmt_num(o['gap_abs'], 'money')}" if o.get('gap_abs') is not None else ""
            ev.append(f"{excess_label} {fmt_num(o['excess'], 'money' if unit == 'money' else 'count')}（按整体 {base_label} 水平折算，已剔除大盘影响{gap_txt}），占整体{excess_label} {pct_abs(o['excess_share'])}")
        problems.append({"level": lvl, "object": o["name"],
                         "title": f"{metric_disp} {fmt_num_pct(o['delta'])}，{excess_label}排第 {i+1}",
                         "evidence": ev, "anchor": meta.get("anchor", "")})

    for o in new_objs[:3]:
        problems.append({"level": "P1", "object": o["name"],
                         "title": f"新户/基期无量：{metric_disp} {fmt_num(o['value'], unit)}，规模占比 {fmt_num_pct(o['share'])}",
                         "evidence": [f"{base_label}无数据，算不了{CMP}；当前 {metric_disp} 与整体 {fmt_num(total, unit)} 相比{'更高' if (o['value'] or 0) > (total or 0) else '更低'}",
                                      f"消耗 {fmt_num(o['raw_num'], 'money')}"],
                         "anchor": meta.get("anchor", "")})

    if decompose:
        top = decompose["factors"][0]
        if top.get("contrib") is not None and abs(top["contrib"]) >= 0.5:
            problems.append({"level": "P0", "object": "全局",
                             "title": f"主因是 {top['name']}（贡献 {fmt_num_pct(top['contrib'])}）",
                             "evidence": [f"{f['name']} {fmt_num(f['value'], 'count' if f['name'] in ('CPM','CPC') else 'rate')}（{base_label} {fmt_num(f['base'], 'count' if f['name'] in ('CPM','CPC') else 'rate')}），{fmt_num_pct(f['delta'])}"
                                          for f in decompose["factors"]],
                             "anchor": meta.get("anchor", "")})

    if len(trend) >= 2:
        a, b = trend[-2]["value"], trend[-1]["value"]
        mom = (b / a - 1) if (a and b) else None
        if mom is not None and worse(mom) and abs(mom) >= th["mom_bad"]:
            problems.append({"level": "P1", "object": f"{trend[-2]['period']}→{trend[-1]['period']}",
                             "title": f"最近一期环比 {fmt_num_pct(mom)}，仍在恶化",
                             "evidence": [f"{trend[-2]['period']} {fmt_num(a, unit)} → {trend[-1]['period']} {fmt_num(b, unit)}"],
                             "anchor": meta.get("anchor", "")})

    # ---------- 解决方法 ----------
    if bad_objs:
        for o in bad_objs[:5]:
            actions.append({"level": "P0" if (o["excess_share"] or 0) >= 0.3 else "P1",
                            "object": o["name"],
                            "text": f"先动 {o['name']}：{metric_disp} {fmt_num_pct(o['delta'])}（{base_label} {fmt_num(o['base'], unit)}），{excess_label} {fmt_num(o['excess'], 'money' if unit == 'money' else 'count')}，占整体{excess_label} {pct_abs(o['excess_share'])}；压回 {base_label} 水平即可消除这 {fmt_num(o['excess'], 'money' if unit == 'money' else 'count')}",
                            "basis": f"占整体 {pct_abs(o['share'])}；{base_label} {metric_disp} {fmt_num(o['base'], unit)}"})
    if decompose:
        top = decompose["factors"][0]
        cfg_acts = cfg.get("actions", {}).get(metric, [])
        for t in cfg_acts[:2]:
            actions.append({"level": "P1", "object": "全局", "text": t,
                            "basis": f"因子拆解显示 {top['name']} 变化 {fmt_num_pct(top['delta'])}"})
    if not actions:
        actions.append({"level": "P2", "object": "全局", "text": f"当前 {metric_disp} 未超阈值，按周盯环比，连续两期恶化再动手", "basis": ""})

    # ---------- 缺口 ----------
    missing = []
    if not has_base:
        missing.append("没有基期（{CMP}/上期）数据，只能看绝对值与趋势，同比结论不成立")
    if not periods:
        missing.append("没有时间列，无法出趋势，只有截面对比")
    if is_derived and metric in FACTORS and not decompose:
        missing.append(f"{metric_disp} 的因子拆解需要 {'/'.join(f[0] for f in FACTORS[metric])} 对应底层列，数据缺，未做归因")
    if len(objs) < 2:
        missing.append("只有一个对象，没有横向对比")

    # ---------- 一句话结论 ----------
    one = f"{meta.get('source','数据')}：{metric_disp} {fmt_num(total, unit)}"
    if delta is not None:
        one += f"，{base_label} {fmt_num(total_base, unit)}，{CMP} {fmt_num_pct(delta)}"
    if bad_objs:
        top_bad = bad_objs[0]
        one += f"；主因在 {top_bad['name']}（{fmt_num_pct(top_bad['delta'])}，{excess_label} {fmt_num(top_bad['excess'], 'money' if unit == 'money' else 'count')}，占整体{excess_label} {pct_abs(top_bad['excess_share'])}）"
    if decompose and decompose["factors"]:
        one += f"，因子以 {decompose['factors'][0]['name']} 为主（{fmt_num_pct(decompose['factors'][0]['delta'])}）"

    focus_block = None
    if args.focus and os.path.exists(args.focus):
        focus_block = json.load(open(args.focus, encoding="utf-8"))

    out = {
        "meta": {
            "title": args.title or f"{args.subject or meta.get('source','')} {metric_disp} 诊断",
            "subject": args.subject or meta.get("source", ""),
            "metric": metric, "metric_label": metric_label, "unit": unit, "direction": direction,
            "baseline_label": base_label,
            "periods": all_periods, "mode": mode,
            "source": meta.get("source", ""), "anchor": meta.get("anchor", ""),
            "generated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
            "objects": len(objs), "rows": meta.get("clean_rows"),
            "threshold": th["yoy_bad"],
        },
        "overall": {"value": total, "base": total_base, "delta": delta},
        "kpis": kpis,
        "objects": objs,
        "trend": trend,
        "decompose": decompose,
        "problems": problems,
        "actions": actions,
        "missing": missing,
        "focus": focus_block,
        "one_line": one,
    }
    json.dump(out, open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"诊断完成：{metric_disp} = {fmt_num(total, unit)}（{base_label} {fmt_num(total_base, unit)}，{fmt_num_pct(delta)}）")
    print(f"  问题 {len(problems)} 条，动作 {len(actions)} 条，缺口 {len(missing)} 条 → {os.path.abspath(args.out)}")
    if focus_block:
        c = focus_block.get("counts") or {}
        print(f"  字段聚焦：用 {c.get('target', 0) + c.get('signal', 0)} 个有效字段，"
              f"不看 {c.get('noise', 0) + c.get('redundant', 0) + c.get('drop_sparse', 0) + c.get('drop_constant', 0)} 个")
    for p in problems[:6]:
        print(f"  [{p['level']}] {p['object']} · {p['title']}")


def fmt_num(v, unit="money"):
    if v is None:
        return "—"
    if unit == "money":
        return f"{v/10000:,.1f}万" if abs(v) >= 10000 else f"{v:,.1f} 元"
    if unit == "rate":
        return f"{v*100:,.2f}%"
    if unit == "ratio":
        return f"{v:,.2f}"
    return f"{v:,.0f}"


def pct_abs(v):
    return fmt_num_pct(v).lstrip("+")


def fmt_num_pct(v):
    return "—" if v is None else f"{v*100:+.1f}%"


if __name__ == "__main__":
    main()
