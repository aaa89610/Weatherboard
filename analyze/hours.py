#!/usr/bin/env python3
"""三日內下雨時段（逐時）——從快照算出 report.json 的 outlook_hours。

純函式，不讀寫檔案。由 local_update.py 的 hours（填寫）與 check（查核）、load.py 的摘要共用，
三處算出來的一定一樣；判讀端只寫每一列的「建議」（advice）。

資料來源（fetch_v2.py parser 8 起）：
  forecasts.yr.hourly[地點]   = [[MM/DD, 時, mm], ...]         挪威氣象局（yr.no）逐時，約未來 60 小時（含 0）
  forecasts.yr.blocks[地點]   = [[MM/DD, 時, 小時數, mm], ...]  逐時涵蓋範圍之後的 6 小時預報
  forecasts.cwa_pop.by_loc    = [{date, hour, span, wx, pop, temp_c}, ...]
                                氣象署鄉鎮預報：前 24 筆每小時、之後每 3 小時，約 3 天

報告上 yr 一律稱「挪威氣象局」。時刻一律寫成「下午 1 點到晚上 8 點」：
起點是整點開始，終點是最後一個有雨的小時結束；yr 的「17 時 0.2」是 17:00–18:00 這一小時，寫成「下午 5–6 點」。

列入條件和判準一致：某天某地挪威氣象局日雨量 1 mm 以上，或氣象署當天有 30% 以上的時段；
其餘地點寫成一句「不用帶傘」。
"""
import datetime as dt

LOCS = ['台北市', '板橋區', '中和區', '土城區', '樹林區', '新竹市', '竹北市']
SHORT = {'台北市': '台北', '板橋區': '板橋', '中和區': '中和', '土城區': '土城',
         '樹林區': '樹林', '新竹市': '新竹', '竹北市': '竹北'}
WD = '一二三四五六日'
REL = ['今天', '明天', '後天', '大後天']
# 每小時雨量的雨勢字眼。小 / 中 / 大的分界 2.5、7.6 mm 是美國氣象學會的定義；
# 0.5 以下叫「零星小雨」是本看板自訂的。
INTENS = [(7.6, '大雨'), (2.5, '中雨'), (0.5, '小雨'), (0.1, '零星小雨')]
LEVELS = ('挪行程', '帶傘', '帶折傘')

HEADING = '三日內下雨時段'
INTRO = [
    '<b>挪威氣象局</b>（yr.no）：挪威氣象研究所和挪威公共廣播 NRK 合辦的天氣網站。'
    '台灣的預報由歐洲中期天氣預報中心（ECMWF）的全球模式算出，給的是<b>每小時會下多少雨（mm）</b>；'
    '約 60 小時內每小時一筆，之後每 6 小時一筆。',
    '<b>氣象署</b>：中央氣象署的鄉鎮預報，給的是<b>這段時間下雨的機率（%）</b>；'
    '前 24 小時每小時一筆，之後每 3 小時一筆。一個估「下多少」、一個估「會不會下」，時段對不上很常見，兩邊都列出來。',
    '<b>怎麼判斷</b>：挪威氣象局全天 1 mm 以上，或氣象署有 50% 以上的時段 → 帶傘；'
    '氣象署最高 30–40% → 帶折傘備用；兩邊都沒到 → 不用帶；單日或相鄰兩天合計 30 mm 以上 → 挪行程。'
    '「下午 1 點到晚上 8 點」指 13:00 開始、20:00 結束。色帶上的格子點一下可看該小時的數字。',
]


def _md(d):
    return d.strftime('%m/%d')


def _next(md):
    """MM/DD 的隔天（用閏年 2000 算，02/29 也對；跨年 12/31 → 01/01）。"""
    m, d = map(int, md.split('/'))
    return _md(dt.date(2000, m, d) + dt.timedelta(days=1))


def table_dates(stamp):
    """(日期清單, 今天是否只剩今晚)。早上與中午版（14 時前）：今天起 3 天；午後與入夜版：今晚＋明天起 3 天。"""
    t = dt.datetime.fromisoformat(stamp)
    d0 = t.date()
    if t.hour < 14:
        return [d0 + dt.timedelta(days=i) for i in range(3)], False
    return [d0 + dt.timedelta(days=i) for i in range(4)], True


def _cwa_rows(rows):
    """補上 span（每筆涵蓋幾小時）：舊快照沒有這個欄位，就用和下一筆的間隔推算。"""
    out = []
    for i, r in enumerate(rows):
        span_ = r.get('span')
        if not span_:
            if i + 1 < len(rows):
                nxt = rows[i + 1]
                span_ = (nxt['hour'] - r['hour']) % 24 or 24
            else:
                span_ = out[-1]['span'] if out else 1
        out.append(dict(r, span=span_))
    return out


# ───────────────────────── 白話時刻 ─────────────────────────

def _per(h):
    """整點 h（0–23）屬於哪個時段。"""
    if h == 0:
        return '半夜'
    if h < 6:
        return '凌晨'
    if h < 9:
        return '早上'
    if h < 12:
        return '上午'
    if h == 12:
        return '中午'
    if h < 18:
        return '下午'
    if h == 18:
        return '傍晚'
    return '晚上'


def _h12(h):
    return 12 if h % 12 == 0 else h % 12


def at(h):
    """時刻點：at(14) = '下午 2 點'。"""
    return f'{_per(h % 24)} {_h12(h)} 點'


def _end(b):
    """區間終點 b（1–24）的 (時段, 點)。終點跟著最後一個小時的時段走：6–9 點是「早上 6–9 點」。"""
    if b == 24:
        return '半夜', 12
    if b == 12:
        return '中午', 12
    if b == 13:
        return '下午', 1
    p = _per(b - 1)
    return ('凌晨' if p == '半夜' else p), _h12(b)


def span(a, b):
    """[a, b) 小時區間的白話寫法。span(13, 20) = '下午 1 點到晚上 8 點'；b 超過 24 表示跨到隔天。"""
    if a == 0 and b == 24:
        return '整天'
    nxt = ''
    if b > 24:
        nxt, b = '隔天', b - 24
    p1, h1 = _per(a), _h12(a)
    p2, h2 = _end(b)
    if not nxt and p1 == p2 and p1 != '半夜':
        return f'{p1} {h1}–{h2} 點'
    return f'{p1} {h1} 點到{nxt}{p2} {h2} 點'


def intensity(v):
    for t, w in INTENS:
        if v >= t:
            return w
    return ''


def _f(v):
    return f'{v:.1f}'


# ───────────────────────── 每地每天 ─────────────────────────

def yr_day(hourly, blocks, md):
    """挪威氣象局某地某天的 (白話描述, 色帶格子)。格子 = [起點, 小時數, mm, 是否 6 小時總量]。"""
    hrs = [(h, v or 0) for d, h, v in hourly if d == md]
    cells = [[h, 1, v, 0] for h, v in hrs]
    blk = []
    for d, h, n, v in blocks:
        if d == md:
            blk.append((h, n, v or 0))
            cells.append([h, min(n, 24 - h), v or 0, 1])
        elif h + n > 24 and _next(d) == md:
            # 前一天開始、跨過午夜的 6 小時格：今天也畫出來（文字只在起始那天寫）
            cells.append([0, h + n - 24, v or 0, 1])
    groups = []                                   # 連續有雨（0.1 mm 以上）的整點
    for h, v in hrs:
        if v < 0.1:
            continue
        if groups and h == groups[-1][-1][0] + 1:
            groups[-1].append((h, v))
        else:
            groups.append([(h, v)])
    parts = []
    for g in groups:
        a, b = g[0][0], g[-1][0] + 1
        vs = [v for _, v in g]
        hi, lo = max(vs), min(vs)
        if len(g) == 1:
            parts.append(f'{span(a, b)}{intensity(hi)}（{_f(hi)} mm）')
            continue
        amt = f'每小時 {_f(lo)}–{_f(hi)} mm' if lo != hi else f'每小時 {_f(hi)} mm'
        if hi >= 0.5 and lo != hi:
            ph = min(h for h, v in g if v == hi)     # 同值取較早的整點
            amt += f'，{span(ph, ph + 1)}最大'
        parts.append(f'{span(a, b)}{intensity(hi)}（{amt}）')
    if hrs and not parts:
        text = '沒有雨（每小時都是 0）' if not blk else ''
    else:
        text = '；'.join(parts)
    if blk:
        wet = [f'{span(h, h + n)} {_f(v)} mm' for h, n, v in blk if v >= 0.1]
        tail = f'{at(blk[0][0])}以後只有每 6 小時的總量：' + ('、'.join(wet) if wet else '都是 0')
        if hrs and not parts:
            tail = f'{span(hrs[0][0], hrs[-1][0] + 1)}沒有雨；' + tail
        text = (text + '；' if text else '') + tail
    return text or '沒有預報', sorted(cells)


def cwa_day(rows, md):
    """氣象署某地某天的 (白話描述, 色帶格子)。格子 = [起點, 小時數, 降雨機率, 天氣描述]。
    30–40% 和 50% 以上分開寫（一個帶折傘、一個帶傘）。"""
    day = [r for r in rows if r['date'] == md]
    if not day:
        return '沒有預報', []
    cells = [[r['hour'], min(r['span'], 24 - r['hour']), r.get('pop') or 0, r.get('wx') or ''] for r in day]
    segs = []                                     # [起, 迄, 最低, 最高, 等級, 天氣描述]
    for r in day:
        p = r.get('pop') or 0
        a, b = r['hour'], min(r['hour'] + r['span'], 24)
        tier = 2 if p >= 50 else (1 if p >= 30 else 0)
        if not tier:
            continue
        if segs and segs[-1][4] == tier and segs[-1][1] == a:
            s = segs[-1]
            s[1], s[2], s[3] = b, min(s[2], p), max(s[3], p)
            s[5].append(r.get('wx') or '')
        else:
            segs.append([a, b, p, p, tier, [r.get('wx') or '']])
    end_all = min(day[-1]['hour'] + day[-1]['span'], 24)
    tail = f'；氣象署預報只到{at(end_all)}' if end_all < 24 and day[-1] is rows[-1] else ''
    if not segs:
        top = max((r.get('pop') or 0) for r in day)
        return f'30% 以下（最高 {top}%）' + tail, cells
    # 天氣描述（短暫陣雨、短暫雨…）每筆都在變，寫進來只會更亂；只有提到打雷才寫
    out = []
    for a, b, lo, hi, _, wx in segs:
        pct = f'{lo}%' if lo == hi else f'{lo}–{hi}%'
        out.append(f'{span(a, b)} {pct}' + ('（可能打雷）' if any('雷' in x for x in wx) else ''))
    return '；'.join(out) + tail, cells


def level(yr_mm, pops):
    """判準（和雨量表一樣）：挪威氣象局日雨量 1 mm 以上帶傘；氣象署 50% 以上帶傘、30–40% 帶折傘；取較重的。"""
    top = max(pops) if pops else 0
    if (yr_mm is not None and yr_mm >= 1.0) or top >= 50:
        return '帶傘'
    if top >= 30:
        return '帶折傘'
    return '不用帶'


def days_for(snap):
    """[{date, label, rel, from_hour, rows: [...], dry: [...]}]。
    rows 每列 {locs, level, yr_day, yr, cwa, yr_cells, cwa_cells}；建議（advice）由判讀端補。"""
    fc = snap.get('forecasts', {})
    yr = fc.get('yr', {})
    daily = yr.get('by_loc', {})
    hourly = yr.get('hourly', {})
    blocks = yr.get('blocks', {})
    cwa = {k: _cwa_rows(v) for k, v in (fc.get('cwa_pop', {}).get('by_loc') or {}).items()}
    dates, tonight = table_dates(snap['stamp'])
    t0 = dt.datetime.fromisoformat(snap['stamp'])
    out = []
    for i, d in enumerate(dates):
        md = _md(d)
        k = (d - t0.date()).days
        rel = REL[k] if k < len(REL) else ''
        if rel == '今天' and tonight:
            rel = '今晚'
        groups, dry = {}, []
        for loc in LOCS:
            yv = (daily.get(loc) or {}).get(md)
            rows = cwa.get(loc, [])
            pops = [r.get('pop') or 0 for r in rows if r['date'] == md]
            lv = level(yv, pops)
            # 挪行程：單日 30 mm 以上，或和前後一天合計 30 mm 以上且這天是承載較多的那天
            dl = daily.get(loc) or {}
            if yv is not None:
                for nb in (d - dt.timedelta(days=1), d + dt.timedelta(days=1)):
                    ov = dl.get(_md(nb))
                    if (ov is not None and yv + ov >= 30 and yv >= ov) or yv >= 30:
                        lv = '挪行程'
            if lv == '不用帶':
                dry.append(SHORT[loc])
                continue
            yt, yc = yr_day(hourly.get(loc, []), blocks.get(loc, []), md)
            ct, cc = cwa_day(rows, md)
            yd = None if yv is None else round(yv, 1)
            key = (lv, yd, yt, ct, str(yc), str(cc))
            g = groups.setdefault(key, {'locs': [], 'level': lv, 'yr_day': yd, 'yr': yt, 'cwa': ct,
                                        'yr_cells': yc, 'cwa_cells': cc})
            g['locs'].append(SHORT[loc])
        rows = []
        for g in groups.values():
            g['locs'] = '、'.join(g['locs'])
            rows.append(g)
        out.append({'date': md, 'label': f'{d.month}/{d.day}（{WD[d.weekday()]}）', 'rel': rel,
                    'from_hour': t0.hour if i == 0 else 0, 'rows': rows, 'dry': dry})
    return out


def strip_advice(days):
    """比對用：去掉判讀寫的建議，只留程式算的部分。"""
    return [dict(d, rows=[{k: v for k, v in r.items() if k != 'advice'} for r in d['rows']]) for d in days]


def digest_lines(days):
    """給 load.py 摘要用的純文字。"""
    out = []
    for d in days:
        out.append(f"{d['date']} {d['label']} {d['rel']}（從 {d['from_hour']} 時起）")
        for r in d['rows']:
            yd = '未取得' if r['yr_day'] is None else f"{r['yr_day']:.1f}"
            out.append(f"  {r['locs']}｜{r['level']}｜挪威氣象局日雨量 {yd}")
            out.append(f"    挪威氣象局：{r['yr']}")
            out.append(f"    氣象署：{r['cwa']}")
        if d['dry']:
            out.append(f"  不用帶：{'、'.join(d['dry'])}")
    return out
