#!/usr/bin/env python3
"""把判讀結果（dict）渲染成 HTML 報告。

版型固定在這裡，內容由 report.json 提供 —— 判讀者只需產生 JSON，
不必每次重寫 CSS。純函式：render(report) -> str。
"""
import json, os, sys, html, datetime as dt
from zoneinfo import ZoneInfo

CSS = """
:root{--bg:#080b12;--panel:#0e1420;--panel-2:#131b2a;--line:#1e2a3d;--ink:#dbe5f2;
 --dim:#7d8da5;--faint:#556377;--cyan:#35e0d8;--amber:#ffb636;--red:#ff5a6e;
 --green:#4ade80;--violet:#a78bfa;--mono:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);line-height:1.65;
 font-family:system-ui,-apple-system,"Noto Sans TC","Segoe UI",sans-serif;-webkit-font-smoothing:antialiased}
body::before{content:"";position:fixed;inset:0;pointer-events:none;z-index:0;
 background:radial-gradient(900px 500px at 12% -10%,rgba(53,224,216,.10),transparent 60%),
 radial-gradient(700px 400px at 95% 0%,rgba(167,139,250,.08),transparent 60%)}
.wrap{position:relative;z-index:1;max-width:1040px;margin:0 auto;padding:0 16px 72px}
header{padding-block:40px 24px;border-bottom:1px solid var(--line)}
.eyebrow{font-family:var(--mono);font-size:11px;letter-spacing:.22em;color:var(--cyan);
 text-transform:uppercase;margin:0 0 10px;display:flex;align-items:center;gap:9px}
.eyebrow::before{content:"";width:6px;height:6px;border-radius:50%;background:var(--cyan);box-shadow:0 0 12px var(--cyan)}
h1{margin:0;font-size:clamp(25px,4.6vw,38px);letter-spacing:-.02em;font-weight:650}
.sub{color:var(--dim);margin:10px 0 0;font-size:14.5px}
.meta{display:flex;flex-wrap:wrap;gap:8px;margin-top:18px}
.chip{font-family:var(--mono);font-size:11.5px;color:var(--dim);border:1px solid var(--line);
 background:var(--panel);border-radius:999px;padding:5px 12px}
.chip b{color:var(--ink);font-weight:600}
h2{font-size:12px;font-family:var(--mono);letter-spacing:.2em;text-transform:uppercase;
 color:var(--faint);margin:44px 0 16px;padding-bottom:9px;border-bottom:1px solid var(--line)}
.alert{margin-top:14px;border:1px solid rgba(255,90,110,.42);border-left:3px solid var(--red);
 background:linear-gradient(90deg,rgba(255,90,110,.11),rgba(255,90,110,.02));border-radius:10px;padding:16px 18px}
.alert.amber{border-color:rgba(255,182,54,.42);border-left-color:var(--amber);
 background:linear-gradient(90deg,rgba(255,182,54,.10),rgba(255,182,54,.02))}
.alert .tag{font-family:var(--mono);font-size:11px;letter-spacing:.16em;color:var(--red);text-transform:uppercase;font-weight:700}
.alert.amber .tag{color:var(--amber)}
.alert h3{margin:7px 0 6px;font-size:17px}
.alert p{margin:0;color:var(--dim);font-size:14px}
.banner{margin-top:14px;border-radius:10px;padding:16px 18px;border:1px solid rgba(167,139,250,.4);
 border-left:3px solid var(--violet);background:linear-gradient(90deg,rgba(167,139,250,.10),rgba(167,139,250,.02))}
.banner .tag{font-family:var(--mono);font-size:11px;letter-spacing:.16em;color:var(--violet);text-transform:uppercase;font-weight:700}
.banner h3{margin:7px 0 8px;font-size:17px}
.banner p{margin:0 0 8px;color:var(--dim);font-size:14px}
.banner p:last-child{margin:0}
.nums{display:flex;flex-wrap:wrap;gap:20px;margin:12px 0;font-family:var(--mono)}
.nums div{font-size:12px;color:var(--faint)}
.nums b{display:block;font-size:21px;color:var(--ink);font-weight:600;margin-top:2px}
.grid{display:grid;gap:12px;grid-template-columns:repeat(auto-fill,minmax(232px,1fr))}
.card{background:var(--panel);border:1px solid var(--line);border-radius:11px;padding:15px 16px;position:relative;overflow:hidden}
.card::after{content:"";position:absolute;inset:0 auto 0 0;width:2px;background:var(--rk,var(--faint))}
.card h3{margin:0;font-size:16.5px;font-weight:620}
.card .where{font-size:11.5px;color:var(--faint);font-family:var(--mono);margin-top:2px}
.pop{font-family:var(--mono);font-size:29px;font-weight:600;margin:12px 0 2px;color:var(--rk,var(--ink));letter-spacing:-.02em}
.pop small{font-size:13px;color:var(--faint);font-weight:400;margin-left:3px}
.card dl{margin:11px 0 0;padding-top:11px;border-top:1px solid var(--line);
 display:grid;grid-template-columns:auto 1fr;gap:5px 12px;font-size:13px}
.card dt{color:var(--faint);font-family:var(--mono);font-size:11.5px}
.card dd{margin:0;text-align:right;color:var(--ink)}
.card .src{margin-top:10px;font-family:var(--mono);font-size:10.5px;color:var(--faint);word-break:break-word}
.card .src.warn{color:var(--amber)}
.conflict{background:var(--panel);border:1px solid var(--line);border-radius:11px;padding:16px 18px;
 margin-bottom:11px;border-left:3px solid var(--amber)}
.conflict h3{margin:0 0 9px;font-size:15.5px;display:flex;align-items:baseline;gap:9px;flex-wrap:wrap}
.verdict{font-family:var(--mono);font-size:10.5px;letter-spacing:.11em;text-transform:uppercase;
 padding:3px 9px;border-radius:4px;font-weight:700;white-space:nowrap}
.v-real{background:rgba(255,90,110,.16);color:var(--red)}
.v-scale{background:rgba(255,182,54,.16);color:var(--amber)}
.v-ok{background:rgba(74,222,128,.14);color:var(--green)}
.conflict p{margin:0 0 9px;color:var(--dim);font-size:14px}
.conflict p:last-child{margin-bottom:0}
.conflict .call{color:var(--ink);font-size:15.5px;line-height:1.7;margin:0}
.conflict .call b{color:var(--cyan);font-weight:650}
.more{margin-top:12px;border-top:1px dashed var(--line);padding-top:9px}
.more summary{cursor:pointer;list-style:none;display:inline-flex;align-items:center;gap:7px;
 color:var(--faint);font-family:var(--mono);font-size:12px;letter-spacing:.06em;user-select:none}
.more summary::-webkit-details-marker{display:none}
.more summary::before{content:"";border-left:6px solid currentColor;border-top:4px solid transparent;
 border-bottom:4px solid transparent;transition:transform .15s}
.more[open] summary::before{transform:rotate(90deg)}
.more summary:hover,.more summary:focus-visible{color:var(--ink)}
.more p{margin:10px 0 0}
table{width:100%;border-collapse:collapse;font-size:13.5px}
.scroll{overflow-x:auto;border:1px solid var(--line);border-radius:11px;background:var(--panel)}
th,td{text-align:left;padding:11px 14px;border-bottom:1px solid var(--line);white-space:nowrap}
th{font-family:var(--mono);font-size:10.5px;letter-spacing:.13em;text-transform:uppercase;
 color:var(--faint);font-weight:600;background:var(--panel-2)}
tbody tr:last-child td{border-bottom:none}
td.g{color:var(--dim);white-space:normal;min-width:210px}
.note{background:var(--panel);border:1px solid var(--line);border-left:3px solid var(--violet);
 border-radius:11px;padding:16px 18px;color:var(--dim);font-size:13.5px}
.note b{color:var(--ink)}
.note ul{margin:9px 0 0;padding-left:19px}
.note li{margin-bottom:6px}
.note li:last-child{margin-bottom:0}
footer{margin-top:52px;padding-top:20px;border-top:1px solid var(--line);
 color:var(--faint);font-size:12px;font-family:var(--mono);line-height:1.8}
a{color:var(--cyan);text-decoration:none;border-bottom:1px solid rgba(53,224,216,.3)}
a:hover{border-bottom-color:var(--cyan)}
.m{font-family:var(--mono)}
@media(max-width:560px){.grid{grid-template-columns:1fr 1fr;gap:8px}.card{padding:12px 12px 10px}
 .card .where{display:none}.pop{font-size:22px;margin:6px 0 0}
 .card dl{margin-top:8px;padding-top:8px;gap:3px 8px;font-size:12px}.card dt{font-size:10.5px}}
/* 長的判讀摘要不再擠在標題旁的小標籤裡（會撐破版面），改成標題下的一段 */
.verdict.vblock{display:block;white-space:normal;text-transform:none;letter-spacing:.02em;font-weight:500;
 font-size:12.5px;line-height:1.65;padding:7px 10px;margin:0 0 10px;overflow-wrap:anywhere}
.wrap{overflow-wrap:anywhere}
/* 窄螢幕：表格每一列改成一張小卡，不必左右滑 */
@media(max-width:640px){
 .scroll{overflow:visible;border:none;background:none;border-radius:0}
 .scroll table,.scroll tbody,.scroll td{display:block;width:100%}
 .scroll thead{display:none}
 .scroll tr{display:grid;grid-template-columns:1fr 1fr;gap:6px 14px;background:var(--panel);
  border:1px solid var(--line);border-radius:11px;padding:11px 14px;margin-bottom:9px}
 .scroll td{border:none;padding:0;white-space:normal;min-width:0}
 .scroll td::before{content:attr(data-label);display:block;font-family:var(--mono);font-size:10.5px;
  letter-spacing:.06em;color:var(--faint)}
 .scroll td:first-child{grid-column:1/-1;font-weight:650;font-size:15px}
 .scroll td:first-child::before{display:none}
 .scroll td.g{grid-column:1/-1;min-width:0;padding-top:6px;border-top:1px dashed var(--line)}
 .scroll td.g:empty{display:none}
}
/* 三日內帶傘時段（判斷後的結果） */
.hx{--l2:#35e0d8;--l1:#ffb636;--zero:#1b2434;--past:#121926}
.hx-intro{color:var(--dim);font-size:13.5px;margin:-4px 0 14px}
.legend{display:flex;flex-wrap:wrap;gap:6px 16px;margin-top:6px;font-size:12px;color:var(--dim)}
.sw{display:inline-block;width:14px;height:10px;border-radius:2px;vertical-align:-1px;margin-right:4px}
.hday{margin-bottom:18px}
.hday-h{font-size:15px;margin:0 0 8px;font-weight:650;display:flex;align-items:baseline;gap:8px}
.hday-h span{font-family:var(--mono);font-size:11.5px;color:var(--cyan);letter-spacing:.08em}
.hrow{background:var(--panel);border:1px solid var(--line);border-radius:11px;padding:12px 15px;margin-bottom:8px}
.hrow-top{display:flex;align-items:center;justify-content:space-between;gap:10px}
.hloc{font-size:15.5px;font-weight:650}
.lv{font-size:12.5px;font-weight:700;padding:3px 10px;border-radius:999px;white-space:nowrap}
.lv-umb{background:rgba(53,224,216,.14);color:var(--cyan)}
.lv-fold{background:rgba(255,182,54,.15);color:var(--amber)}
.lv-move{background:rgba(255,90,110,.16);color:var(--red)}
.when{margin:7px 0 9px;font-size:15px;line-height:1.6}
.when div+div{margin-top:2px}
.when b{font-weight:650;margin-right:6px}
.when .k2{color:var(--cyan)}.when .k1{color:var(--amber)}
.cells{display:grid;grid-template-columns:repeat(24,1fr);gap:1px;height:12px}
.cells i{display:block;border-radius:2px;background:var(--zero);min-width:0}
.cells i.past{background:repeating-linear-gradient(135deg,var(--past) 0 3px,transparent 3px 6px)}
.cells i.l2{background:var(--l2)}.cells i.l1{background:var(--l1)}
.ticks{display:grid;grid-template-columns:repeat(4,1fr);font-family:var(--mono);font-size:10px;color:var(--faint);
 position:relative;height:13px;margin-top:3px}
.ticks i{font-style:normal}
.ticks i:last-child{position:absolute;right:0}
.dry{font-size:14px;color:var(--dim);margin:0;padding:9px 13px;border:1px dashed var(--line);border-radius:9px}
.card details.src-more{margin-top:10px}
.card details.src-more summary{cursor:pointer;font-family:var(--mono);font-size:11px;color:var(--faint);list-style:none}
.card details.src-more summary::-webkit-details-marker{display:none}
.card details.src-more summary::before{content:"▸ "}
.card details.src-more[open] summary::before{content:"▾ "}
.note details summary{cursor:pointer;color:var(--ink)}
"""

def e(s):
    return html.escape(str(s), quote=False) if s is not None else ''

# 判讀文字要能強調關鍵字與換行，但不接受任意 HTML：先整段跳脫，再放行白名單。
_ALLOW = {'&lt;b&gt;': '<b>', '&lt;/b&gt;': '</b>', '&lt;br&gt;': '<br>',
          '&lt;m&gt;': '<span class="m">', '&lt;/m&gt;': '</span>'}

def _rich(s):
    out = e(s)
    for k, v in _ALLOW.items():
        out = out.replace(k, v)
    return out

def _staleness(r):
    """依 source_stamp 自動算資料年齡。超過 3 小時就回一則橫幅。

    放在渲染層而不是判讀層：判讀者可能忘記寫，版型不會忘。
    """
    stamp = r.get('source_stamp')
    if not stamp:
        return None
    try:
        t = dt.datetime.fromisoformat(stamp)
    except Exception:
        return None
    if t.tzinfo is None:
        t = t.replace(tzinfo=ZoneInfo('Asia/Taipei'))
    mins = int((dt.datetime.now(ZoneInfo('Asia/Taipei')) - t).total_seconds() // 60)
    if mins <= 180:
        return None
    h, m = divmod(mins, 60)
    return {'level': 'amber', 'tag': '● 注意 · 資料非即時',
            'title': f'觀測資料已是 {h} 小時 {m} 分鐘前的狀態',
            'body': f'本頁的實測值來自 <m>{stamp}</m> 的快照，不是此刻的天氣。<br>'
                    '更新由雲端排程執行（每天早上 7 點、上午 11 點、下午 4 點、晚上 9 點），'
                    '某一輪失敗或沒有新資料時，兩次快照之間會相隔較久。<b>判讀內容描述的是該快照時刻的狀態</b>，'
                    '期間天氣可能已經改變。'}


LV_CLS = {'帶傘': 'lv-umb', '帶折傘': 'lv-fold', '挪行程': 'lv-move'}
LV_WORD = {2: '帶傘', 1: '帶折傘', 0: '不用帶', -1: '已過或沒有預報'}


def _hours_mod():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import hours
    return hours


def _strip(cells):
    """24 格色帶：判斷後的等級（帶傘／帶折傘／不用帶／已過）。"""
    H = _hours_mod()
    out = []
    for h, n, x in cells:
        cls = {2: 'l2', 1: 'l1', 0: '', -1: 'past'}[x]
        out.append(f'<i class="{cls}" style="grid-column:{h + 1}/span {n}" '
                   f'title="{html.escape(H.span(h, h + n))} {LV_WORD[x]}"></i>')
    return ''.join(out)


def hours_v2(P, oh):
    """三日內帶傘時段：判斷後的結果，每天每組地點一張卡——等級、幾點到幾點、一條 24 小時色帶。"""
    P.append(f'<h2>{e(oh.get("heading", "三日內帶傘時段"))}</h2><div class="hx">')
    if oh.get('intro'):
        P.append(f'<p class="hx-intro">{_rich(oh["intro"])}<span class="legend">'
                 '<span><i class="sw" style="background:var(--l2)"></i>帶傘</span>'
                 '<span><i class="sw" style="background:var(--l1)"></i>帶折傘</span>'
                 '<span><i class="sw" style="background:var(--zero)"></i>不用帶</span>'
                 '<span><i class="sw" style="background:repeating-linear-gradient(135deg,#2a3448 0 3px,transparent 3px 6px)"></i>已過</span>'
                 '</span></p>')
    for d in oh['days']:
        P.append(f'<section class="hday"><h3 class="hday-h">{e(d["label"])}<span>{e(d.get("rel", ""))}</span></h3>')
        for r in d['rows']:
            # 等級已寫在時段前面，右上角的標籤只留「挪行程」這種要特別注意的
            badge = f'<span class="lv lv-move">{e(r["level"])}</span>' if r['level'] == '挪行程' else ''
            P.append(f'<div class="hrow"><div class="hrow-top"><span class="hloc">{e(r["locs"])}</span>{badge}</div>'
                     '<div class="when">')
            for name, when in r['lines']:
                k = 'k2' if name == '帶傘' else 'k1'
                P.append(f'<div><b class="{k}">{e(name)}</b>{e(when)}</div>')
            P.append(f'</div><div class="cells">{_strip(r["cells"])}</div>'
                     '<div class="ticks"><i>0</i><i>6</i><i>12</i><i>18</i><i>24 點</i></div></div>')
        if d.get('dry'):
            msg = '七地都不用帶傘' if len(d['dry']) == 7 else f"{'、'.join(d['dry'])}不用帶傘"
            P.append(f'<p class="dry">{e(msg)}</p>')
        P.append('</section>')
    P.append('</div>')


def render(r):
    P = []
    P.append('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8">')
    P.append('<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">')
    P.append(f'<title>{e(r["title"])}</title><style>{CSS}</style></head><body><div class="wrap">')

    P.append(f'<header><p class="eyebrow">{e(r.get("eyebrow","判讀報告"))}</p>')
    P.append(f'<h1>{e(r["title"])}</h1><p class="sub">{_rich(r.get("subtitle",""))}</p><div class="meta">')
    for k, v in r.get('chips', []):
        if k in ('抓取', '判讀'):            # 每次都一樣（頁尾已寫），不佔版面
            continue
        P.append(f'<span class="chip">{e(k)} <b>{e(v)}</b></span>')
    P.append('</div></header>')

    # 降雨相關的特報類型。強風、長浪、高溫等與本看板無關，不進版面。
    RAIN_KINDS = ('雨', '颱風')

    def _keep(a):
        """特報要同時滿足：涵蓋本區七地，且與降雨有關。

        areas_ours 是判讀端從快照算出來的實際縣市命中清單，空的就代表不涵蓋本區。
        把條件放在版型層而不是靠判讀端記得，因為「不涵蓋本區」的特報
        連續三輪都被寫進報告，佔掉最大版面卻不影響任何決定。
        """
        if a.get('always'):
            return True                       # 資料過舊橫幅等系統訊息
        if not a.get('areas_ours'):
            return False
        text = f"{a.get('tag', '')} {a.get('title', '')}"
        return any(k in text for k in RAIN_KINDS)

    stale = _staleness(r)
    if stale:
        stale['always'] = True
    for a in ([stale] if stale else []) + [x for x in r.get('alerts', []) if _keep(x)]:
        cls = 'alert amber' if a.get('level') == 'amber' else 'alert'
        P.append(f'<div class="{cls}"><span class="tag">{e(a["tag"])}</span>'
                 f'<h3>{e(a["title"])}</h3><p>{_rich(a["body"])}</p></div>')

    # 三日內帶傘時段（判斷後的結果）放在最前面：讀者最先要知道的是幾點要帶傘。
    # 全部由 local_update.py hours 照判準算出，判讀端不寫這一塊。
    oh = r.get('outlook_hours')
    if oh and oh.get('days'):
        hours_v2(P, oh)

    # 2026-09-22 起不再渲染 terrain 區塊：全區無雨時它只是在解釋「沒事發生」，
    # 佔掉版面卻不影響任何決定。地形分離真的觸發時，由判讀端寫進 findings。

    if r.get('locations'):
        P.append(f'<h2>{e(r.get("loc_heading","各地實測"))}</h2><div class="grid">')
        for c in r['locations']:
            P.append(f'<div class="card" style="--rk:var(--{e(c.get("rank","faint"))})">')
            P.append(f'<h3>{e(c["name"])}</h3><div class="where">{e(c.get("where",""))}</div>')
            P.append(f'<div class="pop">{_rich(c["value"])}</div><dl>')
            for k, v in c.get('rows', []):
                P.append(f'<dt>{e(k)}</dt><dd>{e(v)}</dd>')
            P.append('</dl>')
            if c.get('src'):
                # 測站明細收起來：卡片只留數字，要看再展開
                w = ' warn' if c.get('src_warn') else ''
                P.append(f'<details class="src-more"><summary>測站明細</summary>'
                         f'<div class="src{w}">{_rich(c["src"])}</div></details>')
            P.append('</div>')
        P.append('</div>')

    if r.get('findings'):
        P.append(f'<h2>{e(r.get("find_heading","判讀"))}</h2>')
        for f in r['findings']:
            v, vc = f.get('verdict', ''), e(f.get('cls', 'v-scale'))
            short = len(str(v)) <= 16
            badge = f' <span class="verdict {vc}">{e(v)}</span>' if short and v else ''
            P.append(f'<div class="conflict"><h3>{e(f["title"])}{badge}</h3>')
            # 卡片只留結論（call）；數字依據（verdict）與推論過程（paras）收進「詳細說明」
            more = ([] if short or not v else [f'<p class="m">{e(v)}</p>']) + \
                   [f'<p>{_rich(p)}</p>' for p in f.get('paras', [])]
            if f.get('call'):
                P.append(f'<p class="call">{_rich(f["call"])}</p>')
                if more:
                    P.append('<details class="more"><summary>詳細說明</summary>' + ''.join(more) + '</details>')
            else:
                P.extend(more)
            P.append('</div>')

    def table(heading, t):
        P.append(f'<h2>{e(heading)}</h2><div class="scroll"><table><thead><tr>')
        for h in t['cols']:
            P.append(f'<th>{e(h)}</th>')
        P.append('</tr></thead><tbody>')
        for row in t['rows']:
            cells = []
            for i, c in enumerate(row):
                cls = ' class="g"' if i == len(row) - 1 else ''
                lab = f' data-label="{html.escape(str(t["cols"][i]))}"' if i < len(t['cols']) else ''
                cells.append(f'<td{cls}{lab}>{_rich(c)}</td>')
            P.append('<tr>' + ''.join(cells) + '</tr>')
        P.append('</tbody></table></div>')

    if r.get('outlook'):
        table(r.get('out_heading', '後續展望'), r['outlook'])
    # 氣溫表。結構與 outlook 相同，多一個自己的標題。
    if r.get('outlook_extra'):
        table(r['outlook_extra'].get('heading', '溫度'), r['outlook_extra'])

    if r.get('method'):
        P.append(f'<h2>{e(r.get("method_heading","資料來源與方法"))}</h2><div class="note">')
        P.append(f'{_rich(r["method"]["lead"])}<details><summary>展開判準與資料說明</summary><ul>')
        for li in r['method']['items']:
            P.append(f'<li>{_rich(li)}</li>')
        P.append('</ul></details></div>')

    P.append(f'<footer>{_rich(r.get("footer",""))}</footer></div></body></html>')
    return '\n'.join(P)


if __name__ == '__main__':
    src = sys.argv[1] if len(sys.argv) > 1 else 'report.json'
    out = sys.argv[2] if len(sys.argv) > 2 else 'report.html'
    rep = json.load(open(src, encoding='utf-8'))
    open(out, 'w', encoding='utf-8').write(render(rep))
    print(f'{out} ← {src}  ({os.path.getsize(out)} bytes)')
