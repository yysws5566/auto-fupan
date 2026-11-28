# -*- coding: utf-8 -*-
"""
render_html.py · 出稿：pyramid.json → 单文件 HTML（零外部依赖，可离线打开、可直接发人）

用法：
  python scripts/render_html.py data/pyramid.json -o 复盘.html
"""
import argparse
import datetime
import html
import json
import os


def fmt(v, unit, short=False):
    if v is None:
        return "—"
    if unit == "money":
        if short:
            return f"{v/10000:,.0f}万" if abs(v) >= 10000 else f"{v:,.0f}"
        return f"{v/10000:,.1f}万" if abs(v) >= 10000 else f"{v:,.1f}"
    if short and unit == "count":
        return f"{v/10000:,.1f}万" if abs(v) >= 10000 else f"{v:,.0f}"
    if unit == "rate":
        return f"{v*100:,.2f}%"
    if unit == "ratio":
        return f"{v:,.2f}"
    return f"{v:,.0f}"


def fmtp(v):
    return "—" if v is None else f"{v*100:+.1f}%"


def cls_delta(v, direction):
    if v is None:
        return "flat"
    bad = v > 0 if direction == "lower_better" else v < 0
    if abs(v) < 0.02:
        return "flat"
    return "bad" if bad else "good"


def esc(s):
    return html.escape(str(s if s is not None else ""))


CSS = """
*{box-sizing:border-box;margin:0;padding:0}
html,body{background:#eef2f7}
body{font-family:-apple-system,BlinkMacSystemFont,"Microsoft YaHei","PingFang SC",sans-serif;color:#1b2430;line-height:1.68;font-size:14px;-webkit-font-smoothing:antialiased}
.md-wrap{max-width:1180px;margin:0 auto;padding:28px 22px 72px}
.md-hero{background:linear-gradient(135deg,#0d2137 0%,#17405f 55%,#1d5a6b 100%);color:#fff;border-radius:16px;padding:28px 30px;box-shadow:0 10px 30px rgba(13,33,55,.18)}
.md-hero h1{font-size:23px;font-weight:700;letter-spacing:.3px}
.md-hero .sub{margin-top:9px;font-size:13px;color:#b3cbdc;line-height:1.95}
.md-hero .sub b{color:#d8ecf5;font-weight:600}
.md-hero .oneline{margin-top:16px;background:rgba(255,255,255,.09);border-left:3px solid #43c6d8;border-radius:0 8px 8px 0;padding:12px 15px;font-size:13.5px;color:#eaf6fa}
.md-sec{margin-top:26px}
.md-sec>h2{font-size:16px;font-weight:700;color:#0d2137;display:flex;align-items:center;gap:9px;margin-bottom:12px}
.md-sec>h2 .idx{display:inline-flex;width:22px;height:22px;border-radius:6px;background:#1d5a6b;color:#fff;font-size:12px;align-items:center;justify-content:center;font-weight:700}
.md-kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px}
.md-kpi{background:#fff;border:1px solid #e2e8f0;border-radius:13px;padding:15px 17px;box-shadow:0 2px 8px rgba(20,40,60,.05)}
.md-kpi .lbl{font-size:11.5px;color:#6b7c8f;letter-spacing:.3px}
.md-kpi .val{font-size:25px;font-weight:700;color:#0d2137;margin-top:3px;font-variant-numeric:tabular-nums}
.md-kpi .val.bad{color:#c0392b}.md-kpi .val.good{color:#1e8449}
.md-kpi .dl{font-size:11.5px;margin-top:3px;color:#8896a6}
.md-kpi .dl.bad{color:#c0392b}.md-kpi .dl.good{color:#1e8449}
.md-card{background:#fff;border:1px solid #e2e8f0;border-radius:13px;padding:16px 18px;box-shadow:0 2px 8px rgba(20,40,60,.05)}
.md-card+.md-card{margin-top:12px}
.md-card h3{font-size:13.5px;font-weight:700;color:#17405f;margin-bottom:10px}
.md-tbl{width:100%;border-collapse:collapse;table-layout:fixed;font-size:13px}
.md-tbl th{background:#f3f6fa;color:#4a5f75;font-weight:600;text-align:left;padding:9px 11px;font-size:12.5px;word-break:break-word}
.md-tbl td{padding:9px 11px;border-top:1px solid #eef1f6;vertical-align:top;word-break:break-word;overflow-wrap:anywhere}
.md-tbl tr:hover td{background:#fafcfe}
.md-tbl .num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.md-tbl .bad{color:#c0392b;font-weight:600}
.md-tbl .good{color:#1e8449;font-weight:600}
.md-bar{height:7px;border-radius:4px;background:#e8eef4;overflow:hidden;min-width:40px}
.md-bar>i{display:block;height:100%;background:linear-gradient(90deg,#2b7fa8,#43c6d8)}
.md-bar>i.warn{background:linear-gradient(90deg,#c0662b,#e8a43c)}
.md-tag{display:inline-block;margin-left:6px;padding:1px 6px;border-radius:9px;font-size:10.5px;background:#e8f4fb;color:#1d6c8a;vertical-align:1px}
.md-tag.gray{background:#eef1f5;color:#78889b}
.tag-b,.tag-w,.tag-g{display:inline-block;padding:1px 7px;border-radius:9px;font-size:11px;white-space:nowrap}
.tag-b{background:#e7f5ee;color:#1b7a4b}
.tag-w{background:#fff4e0;color:#9a6a12}
.tag-g{background:#eef1f6;color:#6b7785}
.md-trend{display:flex;align-items:flex-end;gap:6px;height:168px;padding:6px 2px 0}
.md-trend .col{flex:1;display:flex;flex-direction:column;justify-content:flex-end;align-items:center;height:100%;gap:4px}
.md-trend .col i{display:block;width:100%;max-width:44px;background:linear-gradient(180deg,#43c6d8,#2b7fa8);border-radius:4px 4px 0 0;min-height:2px}
.md-trend .col i.hot{background:linear-gradient(180deg,#e8a43c,#c0662b)}
.md-trend .col b{font-size:10.5px;color:#6b7c8f;font-weight:500}
.md-trend .col .tv{font-size:10.5px;color:#41566b;font-variant-numeric:tabular-nums;white-space:nowrap}
.md-prob{border-left:4px solid #c0392b;background:#fff;border-radius:0 11px 11px 0;padding:12px 15px;margin-bottom:9px;border-top:1px solid #eef1f6;border-right:1px solid #eef1f6;border-bottom:1px solid #eef1f6}
.md-prob.p1{border-left-color:#c0662b}
.md-prob.p2{border-left-color:#8a949e}
.md-prob .ph{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.md-prob .lv{font-size:10.5px;font-weight:700;color:#fff;background:#c0392b;border-radius:5px;padding:1px 7px}
.md-prob.p1 .lv{background:#c0662b}.md-prob.p2 .lv{background:#8a949e}
.md-prob .obj{font-size:12px;font-weight:700;color:#17405f}
.md-prob .ti{font-size:13.5px;color:#16202b;font-weight:600;margin-top:4px}
.md-prob ul{margin:7px 0 0 16px}
.md-prob li{font-size:12.8px;color:#42566a;margin:3px 0;line-height:1.62}
.md-act{display:grid;grid-template-columns:52px 1fr;gap:10px;background:#fff;border:1px solid #e2e8f0;border-radius:11px;padding:12px 14px;margin-bottom:9px}
.md-act .lv{font-size:11px;font-weight:700;color:#0d2137;background:#e7f2f6;border-radius:6px;padding:3px 0;text-align:center;height:fit-content}
.md-act .lv.p0{background:#fdecea;color:#c0392b}
.md-act .lv.p1{background:#fdf0e6;color:#c0662b}
.md-act .tx{font-size:13px;color:#1b2430}
.md-act .bs{font-size:11.5px;color:#7c8b9b;margin-top:3px}
.md-miss{background:#fffbe9;border:1px solid #f2e3b3;border-radius:11px;padding:13px 16px;font-size:12.5px;color:#6b5b1f}
.md-miss li{margin:3px 0 3px 16px}
.md-foot{text-align:center;font-size:11.5px;color:#95a3b3;margin-top:26px}
.md-2col{display:grid;grid-template-columns:1fr 1fr;gap:12px}
@media(max-width:860px){.md-2col{grid-template-columns:1fr}.md-hero{padding:22px 18px}}
@media print{body{background:#fff}.md-hero{box-shadow:none}}
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("diag")
    ap.add_argument("-o", "--out", default="复盘.html")
    args = ap.parse_args()

    D = json.load(open(args.diag, encoding="utf-8"))
    m = D["meta"]
    unit = m["unit"]
    direction = m["direction"]
    METRIC = m.get("metric_label") or m["metric"]
    base_label = m.get("baseline_label") or "基期"
    CMP = "同比" if ("去年" in str(base_label) or "同期" in str(base_label)) else "对比"

    # ---- KPI ----
    kpi_html = ""
    for k in D["kpis"]:
        c = cls_delta(k["delta"], direction if k["label"] in (m["metric"], METRIC) else "lower_better")
        kpi_html += f"""<div class="md-kpi"><div class="lbl">{esc(k['label'])}</div>
<div class="val {c}">{fmt(k['value'], k['unit'])}</div>
<div class="dl {c}">{base_label} {fmt(k['base'], k['unit'])} · {fmtp(k['delta'])}</div></div>"""

    # ---- 对象表 ----
    total_exc = max([(o.get("excess") or 0) for o in D["objects"]] + [1]) if any((o.get("excess") or 0) > 0 for o in D["objects"]) else None
    max_exc = max([(o.get("excess") or 0) for o in D["objects"]] + [1])
    rows_html = ""
    shown = 0
    for o in D["objects"]:
        if (o["share"] or 0) < 0.005 and shown > 15:
            continue
        c = cls_delta(o["delta"], direction)
        exc = o.get("excess")
        bar_w = min(100, (exc or 0) / max_exc * 100) if (exc or 0) > 0 else min(100, (o["share"] or 0) * 100)
        tag = ""
        if o.get("is_stopped"):
            tag = ' <span class="md-tag gray">已停投</span>'
        elif o.get("is_new"):
            tag = ' <span class="md-tag">新户</span>'
        exc_txt = fmt(exc, "money") if exc is not None else "—"
        rows_html += f"""<tr><td>{esc(o['name'])}{tag}</td>
<td class="num">{fmt(o['value'], unit) if o['value'] is not None else '—'}</td>
<td class="num">{fmt(o['base'], unit) if o['base'] is not None else '—'}</td>
<td class="num {c}">{fmtp(o['delta'])}</td>
<td class="num">{fmtp(o['share']).lstrip('+')}</td>
<td class="num {c}">{exc_txt}</td>
<td class="num">{fmtp(o.get('excess_share')).lstrip('+') if o.get('excess_share') is not None else '—'}</td>
<td><div class="md-bar"><i class="{'warn' if c=='bad' else ''}" style="width:{bar_w:,.0f}%"></i></div></td></tr>"""
        shown += 1

    # ---- 趋势 ----
    trend_html = ""
    if D["trend"]:
        vals = [t["value"] for t in D["trend"] if t["value"] is not None] or [0]
        mx, mn = max(vals), min(vals)
        span = (mx - mn) or (mx or 1)
        for t in D["trend"][-18:]:
            v = t["value"]
            if v is None:
                continue
            # 按 min-max 拉伸：只差几个点也能看出形状；柱子从 18% 起，不会贴底
            h = round(18 + (v - mn) / span * 78)
            hot = " hot" if (t["base"] and direction == "lower_better" and v > t["base"] * 1.3) else ""
            label = t["period"][-5:] if len(t["period"]) > 5 else t["period"]
            trend_html += (f'<div class="col"><span class="tv">{esc(fmt(v, unit, short=True))}</span>'
                           f'<i class="{hot.strip()}" style="height:{h}px" title="{esc(t["period"])} {esc(fmt(v, unit))}"></i>'
                           f'<b>{esc(label)}</b></div>')

    # ---- 拆解 ----
    dec_html = ""
    if D.get("decompose") and D["decompose"]["factors"]:
        f_rows = ""
        for f in D["decompose"]["factors"]:
            fu = "rate" if f["name"] in ("CTR", "CVR") else "money"
            c = cls_delta(f["delta"], "lower_better")
            f_rows += f"""<tr><td>{esc(f['name'])}</td><td class="num">{fmt(f['base'], fu)}</td><td class="num">{fmt(f['value'], fu)}</td>
<td class="num {c}">{fmtp(f['delta'])}</td><td class="num {c}">{fmtp(f['contrib'])}</td></tr>"""
        dec_html = f"""<div class="md-card"><h3>因子拆解 {esc(D['decompose']['formula'])}</h3>
<table class="md-tbl"><thead><tr><th style="width:18%">因子</th><th style="width:20%" class="num">{base_label}</th><th style="width:20%" class="num">本期</th><th style="width:20%" class="num">变化</th><th style="width:22%" class="num">对整体贡献</th></tr></thead>
<tbody>{f_rows}</tbody></table>
<div style="font-size:11.5px;color:#7c8b9b;margin-top:8px">贡献 = 该因子对数变化 ÷ 指标对数变化；正贡献表示把指标往上推。</div></div>"""

    # ---- 问题 ----
    prob_html = ""
    for p in D["problems"]:
        lv = p["level"].lower()
        ev = "".join(f"<li>{esc(e)}</li>" for e in p.get("evidence", []))
        prob_html += f"""<div class="md-prob {lv}"><div class="ph"><span class="lv">{esc(p['level'])}</span><span class="obj">{esc(p['object'])}</span></div>
<div class="ti">{esc(p['title'])}</div>{f'<ul>{ev}</ul>' if ev else ''}</div>"""

    # ---- 动作 ----
    act_html = ""
    for a in D["actions"]:
        lv = a["level"].lower()
        act_html += f"""<div class="md-act"><div class="lv {lv}">{esc(a['level'])}</div><div><div class="tx">{esc(a['text'])}</div>
{f'<div class="bs">依据：{esc(a["basis"])}</div>' if a.get('basis') else ''}</div></div>"""

    # ---- 缺口 ----
    miss_html = ""
    if D["missing"]:
        miss_html = f"""<div class="md-sec"><h2><span class="idx">!</span>没算出来的（不补 0，标缺）</h2>
<div class="md-miss"><ul>{''.join(f'<li>{esc(x)}</li>' for x in D['missing'])}</ul></div></div>"""

    # ---- 金字塔导读：塔尖 + 六层论点（结论先行） ----
    pyr = D.get("pyramid") or {}
    layers_html = ""
    if pyr.get("layers"):
        lrs = ""
        for ly in pyr["layers"]:
            dim = "" if ly.get("has_data") else ' <span class="md-tag gray">缺数据</span>'
            lrs += (f'<tr><td style="width:9%"><b>{esc(ly["name"])}</b></td>'
                    f'<td style="width:20%;color:#6b7c8f;font-size:12px">{esc(ly["note"])}</td>'
                    f'<td>{esc(ly["verdict"])}{dim}</td></tr>')
        layers_html = f"""<div class="md-sec"><h2><span class="idx">0</span>金字塔导读</h2>
<div class="md-card" style="padding:14px 16px 6px">
<div style="font-size:13px;color:#3b4a57;margin-bottom:10px">结论先行：一句话答案 + 六层论点，每层一句带数字。想深看哪层，往下翻对应章节。</div>
<table class="md-tbl"><thead><tr><th>层级</th><th>这层看什么</th><th>论点</th></tr></thead>
<tbody>{lrs}</tbody></table></div></div>"""

    # ---- 塔基口径声明 ----
    cal_html = ""
    if pyr.get("calibers"):
        cal_html = f"""<div class="md-sec"><h2><span class="idx">!</span>口径声明（每个数怎么算的）</h2>
<div class="md-card"><ul style="margin:4px 0 4px 18px">{''.join(f'<li style="font-size:12.5px;color:#42566a;margin:4px 0">{esc(c)}</li>' for c in pyr['calibers'])}</ul></div></div>"""

    period_desc = " ~ ".join(m["periods"]) if m.get("periods") else "未提供时间列"
    anchor = m.get("anchor") or "未填（建议写清后台/页面/取数时间）"

    # ---- 字段聚焦（降噪）：用了哪些字段、排除了什么、为什么 ----
    foc_html = ""
    foc = D.get("focus") or {}
    if foc.get("fields"):
        vcn = {"target": "目标", "signal": "有效信号", "weak": "仅参考", "redundant": "重复列",
               "noise": "噪声", "drop_sparse": "缺值过多", "drop_constant": "常量"}
        vcls = {"target": "tag-b", "signal": "tag-b", "weak": "tag-w", "redundant": "tag-g",
                "noise": "tag-g", "drop_sparse": "tag-g", "drop_constant": "tag-g"}
        fr = []
        for f in foc["fields"]:
            r_txt = "—" if f.get("r") is None else f"{f['r']:+.2f}"
            e_txt = "—" if f.get("eta2") is None else f"{f['eta2']:.2f}"
            fr.append(
                f"<tr><td>{esc(f['display'])}</td>"
                f"<td class=\"num\">{f['coverage']:.0%}</td>"
                f"<td class=\"num\">{r_txt}</td>"
                f"<td class=\"num\">{e_txt}</td>"
                f"<td><span class=\"{vcls.get(f['verdict'],'tag-g')}\">{vcn.get(f['verdict'],f['verdict'])}</span></td>"
                f"<td style=\"font-size:12px;color:#57646f\">{esc(f['why'])}</td></tr>")
        c = foc.get("counts") or {}
        used_n = (c.get("target") or 0) + (c.get("signal") or 0)
        skip_n = (c.get("noise") or 0) + (c.get("redundant") or 0) + (c.get("drop_sparse") or 0) + (c.get("drop_constant") or 0)
        foc_html = f"""<div class="md-sec"><h2><span class="idx">2</span>字段聚焦（降噪）</h2>
<div class="md-card" style="padding:14px 16px 6px">
<div style="font-size:13px;color:#3b4a57;margin-bottom:10px">数据里有 <b>{len(foc['fields'])}</b> 个数值字段。按「{esc(foc.get('metric_display') or METRIC)}」筛出 <b>{used_n}</b> 个真正有用的，排除 <b>{skip_n}</b> 个无关或重复的，避免噪声带偏结论。列名一律保持原样，不做改名。</div>
<table class="md-tbl"><thead><tr><th style="width:20%">字段（原名）</th><th style="width:9%" class="num">覆盖</th><th style="width:9%" class="num">与指标相关 r</th><th style="width:9%" class="num">区分对象 eta²</th><th style="width:9%">判定</th><th>依据</th></tr></thead>
<tbody>{"".join(fr)}</tbody></table>
<div style="font-size:11.5px;color:#7c8b9b;padding:8px 0 10px">r = 与目标指标的相关系数（-1~+1）；eta² = 该字段在多大程度上能区分对象（0~1）。判定用置换检验：把数据打乱 200 次，真实关系要明显强过打乱结果才算有效信号，否则视为噪声。</div>
</div></div>"""

    doc = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(m['title'])}</title>
<style>{CSS}</style></head><body>
<div class="md-wrap">

<div class="md-hero">
  <h1>{esc(m['title'])}</h1>
  <div class="sub">
    指标 <b>{esc(METRIC)}</b> · 诊断对象 <b>{esc(m['subject'])}</b>（{m['objects']} 个）· 区间 <b>{esc(period_desc)}</b><br>
    数据源 <b>{esc(m['source'])}</b> · 证据锚点 <b>{esc(anchor)}</b> · 生成 {esc(m['generated_at'])} · 恶化阈值 {int(m['threshold']*100)}%
  </div>
  <div class="oneline">{esc(D['one_line'])}</div>
</div>

{layers_html}

<div class="md-sec"><h2><span class="idx">1</span>总数据</h2>
<div class="md-kpis">{kpi_html}</div></div>

{foc_html}

<div class="md-sec"><h2><span class="idx">2</span>分数据 · 按对象</h2>
<div class="md-card"><table class="md-tbl">
<thead><tr><th style="width:22%">对象</th><th style="width:11%" class="num">{esc(METRIC)}{'（元）' if m['unit']=='money' else ('（%）' if m['unit']=='rate' else '')}</th><th style="width:11%" class="num">{esc(base_label)}</th>
<th style="width:11%" class="num">{CMP}</th><th style="width:9%" class="num">占整体</th><th style="width:12%" class="num">{'超额成本' if m['direction']=='lower_better' else ('收益缺口' if m['direction']=='higher_better' else '异常金额')}</th><th style="width:9%" class="num">占比</th><th>量级</th></tr></thead>
<tbody>{rows_html}</tbody></table></div></div>

{'<div class="md-sec"><h2><span class="idx">3</span>分数据 · 趋势</h2><div class="md-card"><div class="md-trend">' + trend_html + '</div><div style="font-size:11.5px;color:#7c8b9b;margin-top:8px">柱顶数字为该期值；柱高按「本期最低→最高」等比拉伸，便于看形状，不要用柱高做绝对比较。橙色柱 = 该期比基期恶化 30% 以上。</div></div></div>' if trend_html else ''}

{dec_html}

<div class="md-sec"><h2><span class="idx">4</span>比对问题</h2>{prob_html or '<div class="md-card">未发现超阈值问题。可按周继续盯环比。</div>'}</div>

<div class="md-sec"><h2><span class="idx">5</span>解决方法</h2>{act_html}</div>

{miss_html}

{cal_html}

<div class="md-foot">auto-fupan 自动复盘 · 单文件离线报告 · 数据只来自上方标注的数据源，未做任何估算或补值 · 结论供参考，口径以业务方为准</div>
</div></body></html>"""

    # 章节编号按实际渲染顺序重编，避免某段被省略时跳号（3 → 5）
    import re as _re
    _c = [0]

    def _renum(_m):
        _c[0] += 1
        return f'<span class="idx">{_c[0]}</span>'

    doc = _re.sub(r'<span class="idx">\d+</span>', _renum, doc)

    import os
    os.makedirs(os.path.dirname(os.path.abspath(args.out)) or ".", exist_ok=True)
    open(args.out, "w", encoding="utf-8").write(doc)
    print(f"报告已生成：{os.path.abspath(args.out)}")
    print(f"  对象 {m['objects']} 个 · 问题 {len(D['problems'])} 条 · 动作 {len(D['actions'])} 条 · 缺口 {len(D['missing'])} 条")


if __name__ == "__main__":
    main()
