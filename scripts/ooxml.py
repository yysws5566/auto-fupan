# -*- coding: utf-8 -*-
"""OOXML 公共件：XML 转义、zip 打包、诊断内容的统一取数。

docx / pptx 两个渲染器共用，避免内容口径各写一套。
"""
import zipfile
from xml.sax.saxutils import escape as _esc

# ---- 版式常量（EMU） ----
EMU_PER_PT = 12700
SLIDE_W = 12192000        # 16:9 宽
SLIDE_H = 6858000
MARGIN = 685800           # 0.75 inch


def _as_text(v):
    """evidence 这类字段有时是列表，别把 ['...'] 的 repr 甩到报告里。"""
    if isinstance(v, (list, tuple)):
        return "；".join(_as_text(x) for x in v if _as_text(x))
    return str(v)


def xesc(s):
    """XML 文本转义（& < > 以及双引号）。"""
    return _esc(str(s if s is not None else ""), {'"': "&quot;"})


def pack_zip(path, files):
    """files: {归档内路径: str|bytes}，按 6 个时间戳写一份可打开的 OOXML。"""
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data.encode("utf-8") if isinstance(data, str) else data)


def has_cjk(s):
    return any("\u4e00" <= ch <= "\u9fff" for ch in str(s))


# ---------- 诊断内容 → 通用视图 ----------
def diag_view(D):
    """把 diagnosis.json 压成渲染层要用的样子，docx / pptx 共用同一套口径。"""
    m = D.get("meta", {})
    unit = m.get("unit", "count")
    direction = m.get("direction", "either")
    base_label = m.get("baseline_label") or "基期"
    is_yoy = ("去年" in str(base_label)) or ("同期" in str(base_label))
    cmp_word = "同比" if is_yoy else "对比"

    def fmt(v, u=None, short=False):
        u = u or unit
        if v is None:
            return "—"
        if u == "money":
            if short:
                return f"{v/10000:,.0f}万" if abs(v) >= 10000 else f"{v:,.0f}"
            return f"{v/10000:,.1f}万" if abs(v) >= 10000 else f"{v:,.1f}"
        if short and u == "count":
            return f"{v/10000:,.1f}万" if abs(v) >= 10000 else f"{v:,.0f}"
        if u == "rate":
            return f"{v*100:,.2f}%"
        if u == "ratio":
            return f"{v:,.2f}"
        return f"{v:,.0f}"

    def fmtp(v):
        return "—" if v is None else f"{v*100:+.1f}%"

    # KPI
    kpis = []
    for k in D.get("kpis", []):
        kpis.append({
            "label": k.get("label", ""),
            "value": fmt(k.get("value"), k.get("unit")),
            "base": fmt(k.get("base"), k.get("unit")),
            "delta": fmtp(k.get("delta")),
            "delta_raw": k.get("delta"),
        })

    # 对象（按超额降序，只有超额>0 的进前段，其余补足）
    objs = list(D.get("objects", []))
    pos = [o for o in objs if (o.get("excess") or 0) > 0]
    pos.sort(key=lambda o: -(o.get("excess") or 0))
    others = [o for o in objs if (o.get("excess") or 0) <= 0]
    others.sort(key=lambda o: -(o.get("share") or 0))
    ordered = pos + others
    total_exc = sum((o.get("excess") or 0) for o in pos) or 0

    obj_rows = []
    for o in ordered:
        exc = o.get("excess")
        obj_rows.append({
            "name": o.get("name", ""),
            "value": fmt(o.get("value")),
            "base": fmt(o.get("base")),
            "delta": fmtp(o.get("delta")),
            "delta_raw": o.get("delta"),
            "share": "—" if o.get("share") is None else f"{o.get('share')*100:.1f}%",
            "excess": fmt(exc) if exc is not None else "—",
            "excess_raw": exc,
            "exc_share": (f"{exc/total_exc*100:.1f}%" if (exc and total_exc) else "—"),
            "tag": "已停投" if o.get("is_stopped") else ("新对象" if o.get("is_new") else ("重点" if (exc or 0) > 0 else "")),
        })

    # 趋势
    trend = D.get("trend", []) or []
    first_v = trend[0].get("value") if trend else None
    prev_v = None
    trend_rows = []
    for t in trend:
        v = t.get("value")
        mom = (v / prev_v - 1) if (v and prev_v) else None
        vsb = (v / first_v - 1) if (v and first_v) else None
        trend_rows.append({
            "period": t.get("period") or t.get("label") or "",
            "value": fmt(v),
            "mom": fmtp(mom),
            "vs_base": fmtp(vsb),
        })
        if v:
            prev_v = v

    probs = []
    for p in D.get("problems", []) or []:
        probs.append({
            "level": p.get("level") or "P1",
            "object": p.get("object") or p.get("name") or "",
            "title": p.get("title") or p.get("desc") or "",
            "evidence": _as_text(p.get("evidence") or p.get("why") or ""),
        })

    acts = []
    for a in D.get("actions", []) or []:
        acts.append({
            "level": a.get("level") or "P1",
            "object": a.get("object") or a.get("name") or "",
            "title": a.get("title") or a.get("text") or a.get("desc") or "",
            "detail": _as_text(a.get("detail") or a.get("basis") or a.get("why") or a.get("action") or ""),
        })

    dec = D.get("decompose") or {}

    return {
        "title": f'{m.get("subject") or "数据"} · {m.get("metric_label") or m.get("metric") or ""} 复盘',
        "subject": m.get("subject") or "",
        "metric": m.get("metric_label") or m.get("metric") or "",
        "unit": unit,
        "direction": direction,
        "base_label": base_label,
        "cmp_word": cmp_word,
        "generated_at": m.get("generated_at") or "",
        "one_line": D.get("one_line") or "",
        "kpis": kpis,
        "objects": obj_rows,
        "trend": trend_rows,
        "problems": probs,
        "actions": acts,
        "missing": D.get("missing") or [],
        "decompose": dec,
        "source": m.get("source") or "",
        "anchor": m.get("anchor") or "",
        "rows": m.get("rows") or m.get("total_rows") or "",
        "n_objects": len(objs),
        "periods": [t["period"] for t in trend_rows],
        "fmt": fmt,
        "fmtp": fmtp,
    }
