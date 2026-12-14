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
td.w{white-space:normal;min-width:190px}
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
@media(max-width:560px){.grid{grid-template-columns:1fr}}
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
}
/* 三日內下雨時段 */
.hx{--y1:#0f4a96;--y2:#2370cd;--y3:#519ced;--y4:#b6d5f8;--c1:#8a3d12;--c2:#c75a1e;--c3:#ee8a4a;--c4:#f8bf98;
 --zero:#1b2434;--past:#121926}
.hx-intro{margin-bottom:16px}
.hx-intro p{margin:0 0 8px}
.hx-intro p:last-child{margin:0}
.legend{display:flex;flex-wrap:wrap;gap:6px 14px;margin-top:10px;font-size:12px;color:var(--dim)}
.legend .lg{display:flex;flex-wrap:wrap;align-items:center;gap:4px 8px}
.legend .lg b{color:var(--ink);font-weight:600;margin-right:2px}
.sw{display:inline-block;width:14px;height:10px;border-radius:2px;vertical-align:-1px;margin-right:3px}
.hday{margin-bottom:22px}
.hday-h{font-size:16px;margin:0 0 10px;font-weight:650;display:flex;align-items:baseline;gap:8px}
.hday-h span{font-family:var(--mono);font-size:11.5px;color:var(--cyan);letter-spacing:.08em}
.hrow{background:var(--panel);border:1px solid var(--line);border-radius:11px;padding:13px 15px;margin-bottom:9px}
.hrow-top{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap}
.hloc{font-size:16px;font-weight:650}
.lv{font-size:12.5px;font-weight:700;padding:3px 10px;border-radius:999px;white-space:nowrap}
.lv-umb{background:rgba(53,224,216,.14);color:var(--cyan)}
.lv-fold{background:rgba(255,182,54,.15);color:var(--amber)}
.lv-move{background:rgba(255,90,110,.16);color:var(--red)}
.advice{margin:8px 0 10px;font-size:14.5px;color:var(--ink);line-height:1.7}
.strip{display:grid;grid-template-columns:62px 1fr;gap:4px 8px;align-items:center}
.strip .sl{font-size:11px;color:var(--faint);white-space:nowrap}
.cells{display:grid;grid-template-columns:repeat(24,1fr);gap:1px;height:15px}
.cells i{display:block;border-radius:2px;background:var(--zero);cursor:pointer;min-width:0}
.cells i.past{background:repeating-linear-gradient(135deg,var(--past) 0 3px,transparent 3px 6px);cursor:default}
.cells i.blk{background-image:repeating-linear-gradient(135deg,rgba(8,11,18,.45) 0 2px,transparent 2px 5px)}
.cells i.y1{background-color:var(--y1)}.cells i.y2{background-color:var(--y2)}
.cells i.y3{background-color:var(--y3)}.cells i.y4{background-color:var(--y4)}
.cells i.c1{background-color:var(--c1)}.cells i.c2{background-color:var(--c2)}
.cells i.c3{background-color:var(--c3)}.cells i.c4{background-color:var(--c4)}
.cells i:hover,.cells i.on{outline:2px solid var(--ink);outline-offset:0}
.ticks{display:grid;grid-template-columns:repeat(4,1fr);font-family:var(--mono);font-size:10px;color:var(--faint);
 position:relative;height:13px}
.ticks i{font-style:normal}
.ticks i:last-child{position:absolute;right:0}
.tip{grid-column:2;font-size:12px;color:var(--dim);min-height:18px;font-family:var(--mono)}
.hdesc{margin:8px 0 0;padding-top:9px;border-top:1px solid var(--line);display:grid;
 grid-template-columns:auto 1fr;gap:5px 12px;font-size:13.5px}
.hdesc dt{color:var(--faint);font-size:12px;white-space:nowrap;padding-top:1px}
.hdesc dd{margin:0;color:var(--dim)}
.dry{font-size:13.5px;color:var(--dim);margin:2px 0 0;padding:9px 13px;border:1px dashed var(--line);border-radius:9px}
@media(max-width:560px){.hdesc{grid-template-columns:1fr;gap:2px}.hdesc dd{margin-bottom:6px}
 .strip{grid-template-columns:58px 1fr;gap:4px 6px}}
"""

# 逐時色帶的點選說明（手機沒有滑鼠移上去，改成點一下顯示該小時數字）
JS = """
document.querySelectorAll('.strip').forEach(function(st){
  var tip = st.querySelector('.tip'), dflt = tip.textContent;
  function show(e){ var c = e.target.closest('i[data-t]'); if(!c) return;
    st.querySelectorAll('i.on').forEach(function(x){x.classList.remove('on')});
    c.classList.add('on'); tip.textContent = c.dataset.t; }
  st.addEventListener('mouseover', show); st.addEventListener('click', show);
  st.addEventListener('mouseleave', function(){
    st.querySelectorAll('i.on').forEach(function(x){x.classList.remove('on')}); tip.textContent = dflt; });
});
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
                    '更新在本機排程執行（每日 07、11、16、21 時），電腦關機或未開啟 Claude 時會延後，'
                    '因此兩次快照之間可能相隔數小時。<b>判讀內容描述的是該快照時刻的狀態</b>，'
                    '期間天氣可能已經改變。'}


YR_BINS = [(7.6, 'y4'), (2.5, 'y3'), (0.5, 'y2'), (0.1, 'y1')]
CWA_BINS = [(90, 'c4'), (70, 'c3'), (50, 'c2'), (30, 'c1')]
LV_CLS = {'帶傘': 'lv-umb', '帶折傘': 'lv-fold', '挪行程': 'lv-move'}


def _bin(v, bins):
    for t, c in bins:
        if v >= t:
            return c
    return ''


def _hours_mod():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import hours
    return hours


def _cells(cells, kind, from_hour):
    """24 格色帶。kind = 'yr'（格子 [起, 小時數, mm, 是否 6 小時總量]）或 'cwa'（[起, 小時數, %, 天氣]）。"""
    H = _hours_mod()
    out, cover = [], set()
    if from_hour:
        out.append((0, f'<i class="past" style="grid-column:1/span {from_hour}" title="已過"></i>'))
        cover.update(range(from_hour))
    for c in cells:
        h, n = c[0], c[1]
        if kind == 'yr':
            v, blk = c[2], c[3]
            cls = _bin(v / n if blk else v, YR_BINS)
            if blk:
                t = f'{H.span(h, h + n)} 共 {v:.1f} mm（只有 6 小時總量）'
                cls = (cls + ' blk').strip()
            else:
                t = f'{H.span(h, h + 1)}　{v:.1f} mm' + (f'（{H.intensity(v)}）' if v >= 0.1 else '')
        else:
            v, wx = c[2], c[3]
            cls = _bin(v, CWA_BINS)
            t = f'{H.span(h, h + n)}　降雨機率 {v}%' + (f'（{wx}）' if wx else '')
        cover.update(range(h, h + n))
        out.append((h, f'<i class="{cls}" style="grid-column:{h + 1}/span {n}" data-t="{html.escape(t)}"></i>'))
    for h in range(24):
        if h not in cover:
            out.append((h, f'<i class="past" style="grid-column:{h + 1}/span 1" data-t="{html.escape(H.span(h, h + 1))}　沒有預報"></i>'))
    return ''.join(x for _, x in sorted(out))


def hours_v2(P, oh):
    """三日內下雨時段（第二版）：每天每地一張卡，白話時段 + 24 小時色帶。"""
    P.append(f'<h2>{e(oh.get("heading", "三日內下雨時段"))}</h2><div class="hx">')
    if oh.get('intro'):
        P.append('<div class="note hx-intro">' + ''.join(f'<p>{_rich(x)}</p>' for x in oh['intro']))
        P.append('<div class="legend"><span class="lg"><b>挪威氣象局 每小時雨量</b>'
                 '<span><i class="sw" style="background:var(--zero)"></i>0</span>'
                 '<span><i class="sw" style="background:var(--y1)"></i>零星 0.1–0.4</span>'
                 '<span><i class="sw" style="background:var(--y2)"></i>小雨 0.5–2.4</span>'
                 '<span><i class="sw" style="background:var(--y3)"></i>中雨 2.5–7.5</span>'
                 '<span><i class="sw" style="background:var(--y4)"></i>大雨 7.6 以上 mm</span></span>'
                 '<span class="lg"><b>氣象署 降雨機率</b>'
                 '<span><i class="sw" style="background:var(--zero)"></i>30% 以下</span>'
                 '<span><i class="sw" style="background:var(--c1)"></i>30–40</span>'
                 '<span><i class="sw" style="background:var(--c2)"></i>50–60</span>'
                 '<span><i class="sw" style="background:var(--c3)"></i>70–80</span>'
                 '<span><i class="sw" style="background:var(--c4)"></i>90% 以上</span></span>'
                 '<span class="lg"><span><i class="sw" style="background:repeating-linear-gradient(135deg,#2a3448 0 3px,transparent 3px 6px)"></i>已過或沒有預報</span></span>'
                 '</div></div>')
    for d in oh['days']:
        P.append(f'<section class="hday"><h3 class="hday-h">{e(d["label"])}<span>{e(d.get("rel", ""))}</span></h3>')
        for r in d['rows']:
            P.append('<div class="hrow"><div class="hrow-top">'
                     f'<span class="hloc">{e(r["locs"])}</span>'
                     f'<span class="lv {LV_CLS.get(r["level"], "")}">{e(r["level"])}</span></div>')
            if r.get('advice'):
                P.append(f'<p class="advice">{_rich(r["advice"])}</p>')
            P.append('<div class="strip">'
                     f'<span class="sl">挪威氣象局</span><div class="cells">{_cells(r["yr_cells"], "yr", d["from_hour"])}</div>'
                     f'<span class="sl">氣象署</span><div class="cells">{_cells(r["cwa_cells"], "cwa", d["from_hour"])}</div>'
                     '<span></span><div class="ticks"><i>0</i><i>6</i><i>12</i><i>18</i><i>24 時</i></div>'
                     '<span></span><div class="tip"></div></div>')
            P.append(f'<dl class="hdesc"><dt>挪威氣象局</dt><dd>{e(r["yr"])}</dd>'
                     f'<dt>氣象署</dt><dd>{e(r["cwa"])}</dd></dl></div>')
        if d.get('dry'):
            who = '、'.join(d['dry'])
            msg = '七地都不用帶傘' if len(d['dry']) == 7 else f'{who}不用帶傘'
            P.append(f'<p class="dry">{e(msg)}：挪威氣象局全天雨量不到 1 mm，氣象署降雨機率都在 30% 以下。</p>')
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
                w = ' warn' if c.get('src_warn') else ''
                P.append(f'<div class="src{w}">{_rich(c["src"])}</div>')
            P.append('</div>')
        P.append('</div>')

    if r.get('findings'):
        P.append(f'<h2>{e(r.get("find_heading","判讀"))}</h2>')
        for f in r['findings']:
            v, vc = f.get('verdict', ''), e(f.get('cls', 'v-scale'))
            if len(str(v)) <= 16:
                P.append(f'<div class="conflict"><h3>{e(f["title"])} '
                         f'<span class="verdict {vc}">{e(v)}</span></h3>')
            else:
                P.append(f'<div class="conflict"><h3>{e(f["title"])}</h3>'
                         f'<div class="verdict vblock {vc}">{e(v)}</div>')
            # 結論（call）是卡片主文；推論過程（paras）收進可展開的「詳細說明」
            paras = [f'<p>{_rich(p)}</p>' for p in f.get('paras', [])]
            if f.get('call'):
                P.append(f'<p class="call">{_rich(f["call"])}</p>')
                if paras:
                    P.append('<details class="more"><summary>詳細說明</summary>'
                             + ''.join(paras) + '</details>')
            else:
                P.extend(paras)
            P.append('</div>')

    def table(heading, t, wrap=()):
        P.append(f'<h2>{e(heading)}</h2><div class="scroll"><table><thead><tr>')
        for h in t['cols']:
            P.append(f'<th>{e(h)}</th>')
        P.append('</tr></thead><tbody>')
        for row in t['rows']:
            cells = []
            for i, c in enumerate(row):
                cls = ' class="g"' if i == len(row) - 1 else (' class="w"' if i in wrap else '')
                lab = f' data-label="{html.escape(str(t["cols"][i]))}"' if i < len(t['cols']) else ''
                cells.append(f'<td{cls}{lab}>{_rich(c)}</td>')
            P.append('<tr>' + ''.join(cells) + '</tr>')
        P.append('</tbody></table></div>')

    if r.get('outlook'):
        table(r.get('out_heading', '後續展望'), r['outlook'])
    # 三日內下雨時段（逐時）：前四欄由 local_update.py hours 從快照算出，判讀只寫「建議」欄
    oh = r.get('outlook_hours')
    if oh and oh.get('days'):
        hours_v2(P, oh)
    elif oh:
        table(oh.get('heading', '三日內下雨時段'), oh, wrap=(2, 3))
    # 氣溫表。結構與 outlook 相同，多一個自己的標題。
    if r.get('outlook_extra'):
        table(r['outlook_extra'].get('heading', '溫度'), r['outlook_extra'])

    if r.get('method'):
        P.append(f'<h2>{e(r.get("method_heading","資料來源與方法"))}</h2><div class="note">')
        P.append(f'{_rich(r["method"]["lead"])}<ul>')
        for li in r['method']['items']:
            P.append(f'<li>{_rich(li)}</li>')
        P.append('</ul></div>')

    P.append(f'<footer>{_rich(r.get("footer",""))}</footer></div>')
    if oh and oh.get('days'):
        P.append(f'<script>{JS}</script>')
    P.append('</body></html>')
    return '\n'.join(P)


if __name__ == '__main__':
    src = sys.argv[1] if len(sys.argv) > 1 else 'report.json'
    out = sys.argv[2] if len(sys.argv) > 2 else 'report.html'
    rep = json.load(open(src, encoding='utf-8'))
    open(out, 'w', encoding='utf-8').write(render(rep))
    print(f'{out} ← {src}  ({os.path.getsize(out)} bytes)')
