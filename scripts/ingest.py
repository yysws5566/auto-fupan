# -*- coding: utf-8 -*-
"""
ingest.py · 降噪：任意表格 / 采集结果 → 统一长表 records.json

支持输入：.json（collect.mjs 产物或行数组）、.csv、.xlsx（需 openpyxl）
降噪动作：同义字段合并、数值解析（¥/,/万/%）、日期归一、去重、空列空行剔除、基线列识别

用法：
  python scripts/ingest.py raw.json -o data/records.json --source "XX后台" --anchor "XX后台>报表>2026-01-01~11-25"
  python scripts/ingest.py 表.xlsx -o data/records.json --object-col 账户 --date-col 日期
"""
import argparse
import csv
import json
import os
import re
import sys
from collections import OrderedDict

SYNONYMS = {
    "消耗": ["cost", "spend", "fee", "花费", "消费", "消耗金额", "投放消耗", "金额"],
    "订单": ["order", "orders", "order_cnt", "ord_cnt", "订单数", "成交笔数", "成交订单数", "单量"],
    "成交金额": ["gmv", "revenue", "amount", "成交额", "销售额", "交易额", "成交金额"],
    "曝光": ["show", "shows", "impression", "impressions", "show_cnt", "展现", "展现量", "曝光数", "曝光量"],
    "点击": ["click", "clicks", "click_cnt", "点击数", "点击量"],
    "转化": ["convert", "converts", "convert_cnt", "转化数", "转化量", "转化"],
    "退款金额": ["refund", "refund_amount", "退款", "退款额"],
    "流水": ["flow", "流水账", "流水金额", "入账", "出账"],
}
BASE_HINTS = ["去年", "上期", "同期", "基期", "对比期", "prev", "last", "base", "yoy_base", "_5", "5_"]
OBJECT_HINTS = ["账户", "客户", "账户名", "账户名称", "客户名", "客户名称", "账户id", "客户id",
                "name", "account", "account_name", "customer", "advid", "对象", "门店", "店铺",
                "供应商", "sku", "商品", "项目", "区域", "设备", "品类", "渠道", "城市", "省份",
                "部门", "团队", "supplier", "product", "project", "region", "device", "channel"]
DATE_HINTS = ["date", "day", "stat_date", "dt", "month", "period", "日期", "时间", "月份",
              "统计日期", "周期", "账期", "期间", "年月", "月度", "业务日期", "交易日", "stat_time"]

DATE_PAT = re.compile(r"^(\d{4}[-/]\d{1,2}([-/]\d{1,2})?|\d{8}|\d{4}年\d{1,2}月(\d{1,2}日)?)$")


def looks_like_date_col(col, rows, sample=30):
    """列名看不出来时，按取值猜：80% 以上像日期就算时间列"""
    vals = [str(r.get(col, "")).strip() for r in rows[:200] if str(r.get(col, "")).strip() != ""]
    if len(vals) < 3:
        return False
    vals = vals[:sample]
    hit = sum(1 for v in vals if DATE_PAT.match(v))
    return hit / len(vals) >= 0.8


def num(v):
    """把 '¥1,234.5' '12.3%' '1.2万' '1.5亿' 解析成 float；解析不了返回 None"""
    if v is None:
        return None
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    s = str(v).strip().replace(",", "").replace("¥", "").replace("￥", "").replace("$", "").replace(" ", "")
    if s in ("", "-", "—", "null", "None", "NaN", "nan"):
        return None
    mult = 1.0
    if s.endswith("%"):
        s = s[:-1]
    if s.endswith("万"):
        mult, s = 10000.0, s[:-1]
    elif s.endswith("亿"):
        mult, s = 100000000.0, s[:-1]
    try:
        return float(s) * mult
    except ValueError:
        return None


def norm_key(k):
    return str(k).strip().lower().replace(" ", "").replace("_", "").replace("-", "")


def match_field(key, hints):
    k = norm_key(key)
    for i, h in enumerate(hints):
        if norm_key(h) == k:
            return i
    for i, h in enumerate(hints):
        if norm_key(h) in k or k in norm_key(h):
            return i + 100  # 模糊命中排后
    return -1


def canon_name(key):
    """把原始列名映射到标准指标名（精确 > 别名精确 > 包含）"""
    k = norm_key(key)
    for std, alts in SYNONYMS.items():
        if k == norm_key(std):
            return std
    for std, alts in SYNONYMS.items():
        for a in alts:
            if k == norm_key(a):
                return std
    # 只认「精确」和「别名精确」。不做包含匹配：
    # 通用后台里 "流入金额"/"流出金额" 都含"金额"，一旦按包含匹配就会被并成同一列，
    # 任意业务的自定义列名会被投放口径吃掉。认不出来就保留原列名，让 --metric 直接按原列名取。
    return None
    return None


ID_LIKE = ["id", "编号", "序号", "代码", "code", "no"]


def is_id_col(key):
    k = norm_key(key)
    return any(x in k for x in ID_LIKE)


def norm_date(v):
    s = str(v).strip()
    if not s:
        return None
    m = re.match(r"^(\d{4})[-/年.]?(\d{1,2})[-/月.]?(\d{1,2})?", s)
    if m:
        y, mo, d = m.group(1), m.group(2), m.group(3)
        if d:
            return f"{y}-{int(mo):02d}-{int(d):02d}"
        return f"{y}-{int(mo):02d}"
    if re.match(r"^\d{8}$", s):
        return f"{s[:4]}-{s[4:6]}-{s[6:]}"
    if re.match(r"^\d{6}$", s):
        return f"{s[:4]}-{s[4:]}"
    return s


def load_rows(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".json":
        d = json.load(open(path, encoding="utf-8"))
        if isinstance(d, list):
            return d
        for k in ("rows", "data", "list", "records"):
            if isinstance(d.get(k), list):
                return d[k]
        raise SystemExit("JSON 里找不到行数组（试过 rows/data/list/records）")
    if ext in (".csv", ".txt"):
        with open(path, encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))
    if ext in (".xlsx", ".xlsm"):
        # 优先内置零依赖解析：同事机器不一定有 openpyxl，主路径不能断
        try:
            from xlsx_read import read_xlsx
            _heads, rows = read_xlsx(path, sheet=0)
            return rows
        except SystemExit:
            raise
        except Exception as e:
            try:
                import openpyxl
            except ImportError:
                raise SystemExit(f"读 xlsx 失败：{e}。可把表另存为 csv 再试")
            wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
            ws = wb.active
            it = ws.iter_rows(values_only=True)
            heads = [str(h).strip() if h is not None else f"col{i}" for i, h in enumerate(next(it))]
            return [dict(zip(heads, r)) for r in it if any(x is not None and str(x).strip() != "" for x in r)]
    raise SystemExit(f"不支持的格式 {ext}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("-o", "--out", default="records.json")
    ap.add_argument("--source", default="")
    ap.add_argument("--anchor", default="", help="证据锚点：这份数据来自哪个后台哪个页面哪个时间点")
    ap.add_argument("--object-col", default="")
    ap.add_argument("--date-col", default="")
    ap.add_argument("--name-map", default="", help="json 文件：{原值:展示名}，用于把对象值换成更好读的名字")
    ap.add_argument("--drop", default="", help="逗号分隔的列名，强制不参与指标")
    args = ap.parse_args()

    rows = load_rows(args.input)
    if not rows:
        raise SystemExit("输入没有数据行")
    raw_n = len(rows)

    cols = list(rows[0].keys())
    drop = {c.strip() for c in args.drop.split(",") if c.strip()}

    # ---- 凭证类列一律剔除，绝不进报告 ----
    SENSITIVE = re.compile(r"(cookie|authorization|token|session|passwd|password|secret|signature|ticket|credential|api[_-]?key)", re.I)
    dropped_sensitive = [c for c in cols if SENSITIVE.search(str(c))]
    if dropped_sensitive:
        drop |= set(dropped_sensitive)
        print(f"  已剔除凭证类列（不进报告）：{', '.join(dropped_sensitive)}")

    # ---- 识别对象列 / 日期列 ----
    object_col = args.object_col or None
    date_col = args.date_col or None
    if not object_col:
        best, best_score = None, -1
        for c in cols:
            if c in drop:
                continue
            sc = match_field(c, OBJECT_HINTS)
            if sc >= 0:
                # id 类列只有没有名字列时才用
                if "id" in norm_key(c) and any("name" in norm_key(x) or "名称" in x for x in cols):
                    sc += 500
                if sc < best_score or best_score < 0:
                    best, best_score = c, sc
        object_col = best
    if not date_col:
        for c in cols:
            if c in drop or c == object_col:
                continue
            if match_field(c, DATE_HINTS) >= 0:
                date_col = c
                break
    if not date_col:
        # 列名看不出来就按取值猜（人类做的表，列名经常随手写）
        for c in cols:
            if c in drop or c == object_col or is_id_col(c):
                continue
            if looks_like_date_col(c, rows):
                date_col = c
                break

    # ---- 指标列 ----
    metric_cols = OrderedDict()   # 原列名 -> (标准名, 是否基线)
    used_std = {}                 # 标准名 -> 来源列，防两个不同列被并成一列
    for c in cols:
        if c in (object_col, date_col) or c in drop or is_id_col(c):
            continue
        std = canon_name(c)
        is_base = any(h in str(c) for h in BASE_HINTS)
        if std:
            ukey = (std, is_base)      # 「消耗」和「消耗_去年」是两列，不算冲突
            # 列名一律用原始名：后台字段有自己的含义，改名会毁掉它的语义。
            # canon/synonym 只用于「用户说的指标 → 哪一列」的匹配，不写回数据。
            metric_cols[c] = (str(c).strip() + ("__base" if is_base else ""), is_base)
        else:
            # 未识别的数值列也保留，用原列名
            vals = [num(r.get(c)) for r in rows[:20]]
            if sum(1 for v in vals if v is not None) >= len(vals) * 0.6:
                metric_cols[c] = (str(c).strip() + ("__base" if is_base else ""), is_base)

    name_map = {}
    if args.name_map and os.path.exists(args.name_map):
        name_map = json.load(open(args.name_map, encoding="utf-8"))

    # ---- 逐行降噪 ----
    out_rows = []
    seen = {}
    dropped_empty = 0
    dedup = 0
    conflict = 0
    for r in rows:
        obj = str(r.get(object_col, "")).strip() if object_col else ""
        if object_col and not obj:
            dropped_empty += 1
            continue
        obj = name_map.get(obj, obj)
        period = norm_date(r.get(date_col)) if date_col else ""
        rec = {"object": obj, "period": period or ""}
        any_val = False
        for src, (std, is_base) in metric_cols.items():
            v = num(r.get(src))
            if v is not None:
                rec[std] = v
                any_val = True
        if not any_val:
            dropped_empty += 1
            continue
        key = (obj, period)
        if key in seen:
            prev = seen[key]
            same = all(prev.get(k) == v for k, v in rec.items() if k not in ("object", "period"))
            if same:
                dedup += 1            # 完全一样的行，真重复，丢掉
            elif date_col:
                # 同对象同期、值不同 → 分维度明细行，相加汇总，不丢量
                for k, v in rec.items():
                    if k in ("object", "period"):
                        continue
                    if isinstance(v, (int, float)):
                        prev[k] = (prev.get(k) or 0) + v
                dedup += 1
            else:
                # 没时间列又同对象多行：不敢合并（可能是多期/多维度），原样保留并报警
                conflict += 1
                key = (obj, period, len(out_rows))
                seen[key] = rec
                out_rows.append(rec)
        else:
            seen[key] = rec
            out_rows.append(rec)

    metrics = sorted({std.replace("__base", "") for std, _ in metric_cols.values()})
    objects = sorted({r["object"] for r in out_rows})
    periods = sorted({r["period"] for r in out_rows if r["period"]})

    out = {
        "meta": {
            "source": args.source or os.path.basename(args.input),
            "anchor": args.anchor,
            "input": os.path.abspath(args.input),
            "ingested_at": __import__("datetime").datetime.now().strftime("%Y-%m-%d %H:%M"),
            "object_col": object_col,
            "date_col": date_col,
            "raw_rows": raw_n,
            "clean_rows": len(out_rows),
            "objects": len(objects),
            "periods": periods, "period_first": periods[0] if periods else None, "period_last": periods[-1] if periods else None,
        },
        "fields": [{"name": std, "from": src, "is_base": bool(b)} for src, (std, b) in metric_cols.items()],
        "metrics": metrics,
        "objects": objects,
        "periods": periods,
        "rows": out_rows,
        "report": {"dedup_merged": dedup, "dropped_empty": dropped_empty, "kept_multi_row": conflict,
                   "unmapped_columns": [c for c in cols if c not in metric_cols and c not in (object_col, date_col)]},
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.out)) or ".", exist_ok=True)
    json.dump(out, open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    print(f"读表完成：{raw_n} 行 → {len(out_rows)} 行，{len(objects)} 个对象，{len(periods)} 个时间点")
    print(f"  对象列：{object_col or '（无）'}  时间列：{date_col or '（无）'}")
    print(f"  指标：{', '.join(metrics)}")
    if dedup:
        print(f"  合并同对象同期重复行：{dedup}")
    if conflict:
        print(f"  ! {conflict} 行同对象多行且无时间列，未合并（可能缺时间列，请用 --date-col 指定）")
    if dropped_empty:
        print(f"  丢弃空行：{dropped_empty}")
    unmapped = [c for c in out["report"]["unmapped_columns"] if c not in drop]
    if unmapped:
        print(f"  未纳入的列（非数值或没识别）：{', '.join(unmapped[:8])}")
    print(f"  → {os.path.abspath(args.out)}")


if __name__ == "__main__":
    main()
