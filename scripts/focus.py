# -*- coding: utf-8 -*-
"""降噪：按「你要看的指标」把一堆字段筛成有效信号。

这不是清洗数据（清洗是 ingest 的事），这是分析上的降噪：
后台字段几十上百个，大部分跟你要看的指标没关系，看全量只会被噪声带偏。
这里像股市里筛信号——先算每个字段跟目标指标的关系强度，再决定看不看它。

判定口径（全部可解释，不含玄学打分）：
    target     你要看的那个指标本身
    signal     与指标显著相关（|r| >= 0.3）或能区分对象（eta2 >= 0.15）→ 纳入分析
    weak       有点关系但不够强（0.1 <= |r| < 0.3 或 0.05 <= eta2 < 0.15）→ 参考，不下结论
    noise      |r| < 0.1 且 eta2 < 0.05 → 不看，避免带偏
    redundant  与更强的字段高度共线（|r| >= 0.95）→ 只留信息强的那个
    drop_sparse 覆盖不足 30%
    drop_constant 唯一值 <= 1

用法：
    python scripts/focus.py records.json --metric 流入金额 -o focus.json
"""
import argparse
import json
import math
import os
import random
import sys


def _pairs(a_rows, b_key, a_key):
    xs, ys = [], []
    for r in a_rows:
        x = r.get(a_key)
        y = r.get(b_key)
        if isinstance(x, (int, float)) and isinstance(y, (int, float)):
            xs.append(float(x))
            ys.append(float(y))
    return xs, ys


def pearson(xs, ys):
    n = len(xs)
    if n < 3:
        return None
    mx = sum(xs) / n
    my = sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    syy = sum((y - my) ** 2 for y in ys)
    if sxx <= 0 or syy <= 0:
        return None
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    return sxy / math.sqrt(sxx * syy)


def eta_squared(rows, key, group_key="object"):
    """按对象分组的解释力：这个字段在多大程度上能区分对象。"""
    vals = [(r.get(group_key), r.get(key)) for r in rows]
    vals = [(g, float(v)) for g, v in vals if isinstance(v, (int, float)) and g]
    if len(vals) < 3:
        return None
    n = len(vals)
    grand = sum(v for _, v in vals) / n
    ss_total = sum((v - grand) ** 2 for _, v in vals)
    if ss_total <= 0:
        return None
    groups = {}
    for g, v in vals:
        groups.setdefault(g, []).append(v)
    ss_between = 0.0
    for g, vs in groups.items():
        m = sum(vs) / len(vs)
        ss_between += len(vs) * (m - grand) ** 2
    return ss_between / ss_total


def perm_p(xs, ys, n=200, seed=42):
    """置换检验：打乱一次量，看真实关系强度是不是碰巧。返回 p 值（越小越可信）。"""
    obs = abs(pearson(xs, ys) or 0)
    if obs == 0:
        return 1.0
    rnd = random.Random(seed)
    ys2 = list(ys)
    hit = 0
    for _ in range(n):
        rnd.shuffle(ys2)
        v = pearson(xs, ys2)
        if v is not None and abs(v) >= obs - 1e-12:
            hit += 1
    return (hit + 1) / (n + 1)


def perm_p_eta(rows, key, n=200, seed=42):
    """同上，但打乱的是「对象 → 值」的配对，看组间差异是不是碰巧。"""
    obs = eta_squared(rows, key)
    if not obs:
        return 1.0
    pairs = [(r.get("object"), r.get(key)) for r in rows
             if isinstance(r.get(key), (int, float)) and r.get("object")]
    rnd = random.Random(seed)
    hit = 0
    for _ in range(n):
        vals = [v for _, v in pairs]
        rnd.shuffle(vals)
        fake = [{"object": g, key: v} for (g, _), v in zip(pairs, vals)]
        e = eta_squared(fake, key)
        if e is not None and e >= obs - 1e-12:
            hit += 1
    return (hit + 1) / (n + 1)


def pick_metric(fields, want):
    """用户说的指标 → 实际列名（先精确，再去掉 __base 后精确，最后包含）。"""
    names = [f.get("name") or f.get("std") for f in fields]
    if want in names:
        return want
    bare = {n.replace("__base", ""): n for n in names}
    if want in bare:
        return bare[want]
    for n in names:
        if want in n or n.replace("__base", "") in want:
            return n
    return None


def main():
    ap = argparse.ArgumentParser(description="按指标把字段筛成有效信号")
    ap.add_argument("records", help="ingest.py 产物 records.json")
    ap.add_argument("--metric", required=True, help="你要看的指标")
    ap.add_argument("-o", "--out", default="", help="输出 focus.json（默认与输入同目录）")
    args = ap.parse_args()

    data = json.load(open(args.records, encoding="utf-8"))
    rows = data["rows"]
    fields = data.get("fields") or []
    if not fields:
        numeric = [k for k in rows[0] if k not in ("object", "period")] if rows else []
        fields = [{"name": n, "from": n, "is_base": False} for n in numeric]

    target = pick_metric(fields, args.metric)
    if not target:
        names = [f["name"].replace("__base", "") for f in fields]
        raise SystemExit(f"数据里没有指标「{args.metric}」。可用：{', '.join(sorted(set(names))) or '（无数值列）'}")

    total = len(rows)
    result = []
    for f in fields:
        name = f.get("name") or f.get("std")
        vals = [r.get(name) for r in rows if isinstance(r.get(name), (int, float))]
        coverage = len(vals) / total if total else 0
        uniq = len(set(vals))
        item = {
            "name": name,
            "display": name.replace("__base", "") + ("（基期）" if f.get("is_base") else ""),
            "is_base": bool(f.get("is_base")),
            "coverage": round(coverage, 3),
            "unique": uniq,
            "r": None,
            "eta2": None,
            "verdict": "",
            "why": "",
        }
        if name == target:
            eta = eta_squared(rows, name)
            item.update(verdict="target", why="这是你要看的指标本身", r=1.0,
                        eta2=None if eta is None else round(eta, 3))
            result.append(item)
            continue
        if uniq <= 1:
            item.update(verdict="drop_constant", why="全表同一个值，没有信息量")
            result.append(item)
            continue
        if coverage < 0.3:
            item.update(verdict="drop_sparse", why=f"只有 {coverage:.0%} 的行有值，样本太少")
            result.append(item)
            continue
        xs, ys = _pairs(rows, target, name)
        r = pearson(xs, ys)
        eta = eta_squared(rows, name)
        item["r"] = None if r is None else round(r, 3)
        item["eta2"] = None if eta is None else round(eta, 3)
        ar = abs(r) if r is not None else 0.0
        et = eta if eta is not None else 0.0
        # 显著性：打乱 200 次还比不过，才算真信号；随机字段在组数多时 eta² 天然偏高，不能只看数值
        p_r = perm_p(xs, ys) if len(xs) >= 8 else 1.0
        p_e = perm_p_eta(rows, name) if et else 1.0
        item["p_r"] = round(p_r, 3)
        item["p_eta"] = round(p_e, 3)
        if p_r <= 0.05 or p_e <= 0.05:
            item["verdict"] = "signal"
            bits = []
            if p_r <= 0.05:
                bits.append(f"与指标同向性强 r={r:+.2f}（p={p_r:.2f}）")
            if p_e <= 0.05:
                bits.append(f"能区分对象 eta²={et:.2f}（p={p_e:.2f}）")
            item["why"] = "；".join(bits) + " → 纳入分析"
        elif ar >= 0.1 or et >= 0.05:
            item["verdict"] = "weak"
            item["why"] = f"数值上看有点关系（r={item['r']}，eta²={item['eta2']}），但打乱后同样常见 → 只作参考，不下结论"
        else:
            item["verdict"] = "noise"
            item["why"] = f"与指标无关（r={item['r']}，eta²={item['eta2']}）→ 不看，避免带偏"
        result.append(item)

    # 共线剔除：signal 里两两高相关，只留 |r| 更大的那个
    sig = [x for x in result if x["verdict"] == "signal"]
    sig.sort(key=lambda x: -(abs(x["r"] or 0) + (x["eta2"] or 0)))
    kept = []
    tgt_item = next((x for x in result if x["verdict"] == "target"), None)
    for item in sig:
        if tgt_item:
            xs, ys = _pairs(rows, tgt_item["name"], item["name"])
            rr = pearson(xs, ys)
            if rr is not None and abs(rr) >= 0.95:
                item["verdict"] = "redundant"
                item["why"] = f"跟「{tgt_item['display']}」几乎同一列（r={rr:+.2f}）→ 重复，不看"
                continue
        dup = None
        for k in kept:
            xs, ys = _pairs(rows, k["name"], item["name"])
            rr = pearson(xs, ys)
            if rr is not None and abs(rr) >= 0.95:
                dup = (k, rr)
                break
        if dup:
            item["verdict"] = "redundant"
            item["why"] = f"与 {dup[0]['name']} 高度共线（r={dup[1]:+.2f}）→ 留它一个就够"
        else:
            kept.append(item)

    order = {"target": 0, "signal": 1, "weak": 2, "redundant": 3, "noise": 4,
             "drop_sparse": 5, "drop_constant": 6}
    result.sort(key=lambda x: (order.get(x["verdict"], 9), -(abs(x["r"] or 0))))

    out = {
        "metric": target,
        "metric_display": target.replace("__base", ""),
        "rows": total,
        "objects": data["meta"].get("objects"),
        "periods": data["meta"].get("periods"),
        "fields": result,
        "counts": {
            v: sum(1 for x in result if x["verdict"] == v)
            for v in ("target", "signal", "weak", "redundant", "noise", "drop_sparse", "drop_constant")
        },
        "used": [x["name"] for x in result if x["verdict"] in ("target", "signal")],
        "ignored": [x["name"] for x in result if x["verdict"] in ("noise", "redundant", "drop_sparse", "drop_constant")],
    }

    path = args.out or os.path.join(os.path.dirname(os.path.abspath(args.records)), "focus.json")
    json.dump(out, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    c = out["counts"]
    print(f"字段聚焦：{len(result)} 个字段 → 用 {c['target'] + c['signal']} 个，参考 {c['weak']} 个，"
          f"不看 {c['noise'] + c['redundant'] + c['drop_sparse'] + c['drop_constant']} 个")
    for x in result:
        flag = {"target": "◎", "signal": "●", "weak": "○", "redundant": "◐",
                "noise": "×", "drop_sparse": "×", "drop_constant": "×"}.get(x["verdict"], "?")
        print(f"  {flag} {x['display']}：{x['why']}")
    print(f"  → {path}")


if __name__ == "__main__":
    main()
