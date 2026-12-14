#!/usr/bin/env python3
"""三日內下雨時段（逐時）——從快照算出 report.json 的 outlook_hours 前四欄。

純函式，不讀寫檔案。由 local_update.py 的 hours（填表）與 check（查核）、load.py 的摘要共用，
三處算出來的一定一樣，判讀端只需要寫最後一欄「建議」。

資料來源（fetch_v2.py parser 8 起）：
  forecasts.yr.hourly[地點]   = [[MM/DD, 時, mm], ...]       yr 逐時，約未來 60 小時（含 0）
  forecasts.yr.blocks[地點]   = [[MM/DD, 時, 小時數, mm], ...]  逐時涵蓋範圍之後的 6 小時預報
  forecasts.cwa_pop.by_loc    = [{date, hour, span, wx, pop, temp_c}, ...]
                                氣象署鄉鎮預報：前 24 筆每小時、之後每 3 小時，約 3 天

列入條件（和判準一致，1 mm 以下不追蹤）：某天某地 yr 日雨量 1 mm 以上，或氣象署當天有 30% 以上的時段。
時段寫法沿用報告慣例：「9–11 時」= 9 時、10 時、11 時這三個整點時段（到 12:00 為止）。
"""
import datetime as dt

LOCS = ['台北市', '板橋區', '中和區', '土城區', '樹林區', '新竹市', '竹北市']
SHORT = {'台北市': '台北', '板橋區': '板橋', '中和區': '中和', '土城區': '土城',
         '樹林區': '樹林', '新竹市': '新竹', '竹北市': '竹北'}
WD = '一二三四五六日'
HEADING = '三日內下雨時段（逐時；yr 每小時雨量 mm · 氣象署降雨機率 30% 以上）'
COLS = ['日期', '地點', 'yr 逐時雨量（mm）', '氣象署 30% 以上', '建議']


def _num(v):
    return '0' if not v else f'{v:.1f}'


def _hr(a, b=None):
    return f'{a} 時' if b is None or a == b else f'{a}–{b} 時'


def _md(d):
    return d.strftime('%m/%d')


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
        span = r.get('span')
        if not span:
            if i + 1 < len(rows):
                nxt = rows[i + 1]
                span = (nxt['hour'] - r['hour']) % 24 or 24
            else:
                span = out[-1]['span'] if out else 1
        out.append(dict(r, span=span))
    return out


def yr_cell(hourly, blocks, md):
    """某地某天的 yr 逐時描述。"""
    hrs = [(h, v or 0) for d, h, v in hourly if d == md]
    blk = [(h, n, v or 0) for d, h, n, v in blocks if d == md]
    groups = []                                  # 連續有雨（0.1 mm 以上）的整點
    for h, v in hrs:
        if v < 0.1:
            continue
        if groups and h == groups[-1][-1][0] + 1:
            groups[-1].append((h, v))
        else:
            groups.append([(h, v)])
    parts = []
    for g in groups:
        if len(g) == 1:
            parts.append(f'{_hr(g[0][0])} {_num(g[0][1])}')
        else:
            ph, pv = max(g, key=lambda x: (x[1], -x[0]))     # 同值取較早的整點
            parts.append(f'{_hr(g[0][0], g[-1][0])}（最大 {ph} 時 {_num(pv)}）')
    text = '、'.join(parts) if parts else ('逐時皆 0' if hrs else '')
    last = hrs[-1][0] if hrs else None
    if blk and (last is None or last < 23):
        bp = []
        for h, n, v in blk:
            e = h + n - 1
            span = _hr(h, e) if e <= 23 else f'{h} 時–隔日 {e - 24} 時'
            if v >= 0.1:
                bp.append(f'{span} {_num(v)}')
        head = '只有 6 小時預報：' if last is None else f'；{last + 1} 時後只有 6 小時預報：'
        text += head + ('、'.join(bp) if bp else '皆 0')
    return text or '未涵蓋'


def cwa_cell(rows, md):
    """某地某天氣象署 30% 以上的時段。"""
    day = [r for r in rows if r['date'] == md]
    if not day:
        return '未涵蓋'
    spans = []                                   # [起, 迄, pop]
    for r in day:
        p = r.get('pop') or 0
        end = r['hour'] + r['span'] - 1
        if p >= 30 and spans and spans[-1][2] == p and spans[-1][1] + 1 == r['hour']:
            spans[-1][1] = end
        elif p >= 30:
            spans.append([r['hour'], end, p])
    end_all = day[-1]['hour'] + day[-1]['span'] - 1
    tail = f'（預報只到 {end_all} 時）' if end_all < 23 and day[-1] is rows[-1] else ''
    if spans:
        return '、'.join(f'{_hr(a, min(b, 23))} {p}%' for a, b, p in spans) + tail
    top = max((r.get('pop') or 0) for r in day)
    return f'30% 以下（最高 {top}%）' + tail


def rows_for(snap):
    """回傳 (rows, dates)。rows 每列 [日期, 地點, yr, 氣象署]（建議欄由判讀端補）。"""
    fc = snap.get('forecasts', {})
    yr = fc.get('yr', {})
    daily = yr.get('by_loc', {})
    hourly = yr.get('hourly', {})
    blocks = yr.get('blocks', {})
    cwa = {k: _cwa_rows(v) for k, v in (fc.get('cwa_pop', {}).get('by_loc') or {}).items()}
    dates, tonight = table_dates(snap['stamp'])
    out = []
    for i, d in enumerate(dates):
        md = _md(d)
        label = f'{md} {WD[d.weekday()]}' + (' 今晚' if tonight and i == 0 else '')
        cells = {}
        for loc in LOCS:
            yv = (daily.get(loc) or {}).get(md)
            rows = cwa.get(loc, [])
            wet_cwa = any((r.get('pop') or 0) >= 30 for r in rows if r['date'] == md)
            if not ((yv is not None and yv >= 1.0) or wet_cwa):
                continue
            key = (yr_cell(hourly.get(loc, []), blocks.get(loc, []), md), cwa_cell(rows, md))
            cells.setdefault(key, []).append(SHORT[loc])
        for (yc, cc), locs in cells.items():
            out.append([label, '、'.join(locs), yc, cc])
    if not out:
        rng = f'{_md(dates[0])}–{_md(dates[-1])}'
        out.append([rng, '七地', '每天都在 1 mm 以下', '都在 30% 以下'])
    return out, dates


# ───────────────────────── 第二版：白話時段 + 24 小時色帶 ─────────────────────────
# 時刻一律寫成「下午 1 點到晚上 8 點」：起點是整點開始，終點是最後一個有雨的小時結束。
# yr 的「17 時 0.2」是 17:00–18:00 這一小時的雨量，寫成「下午 5–6 點」。

YR_NAME = '挪威氣象局'
# 每小時雨量的雨勢字眼。小 / 中 / 大的分界 2.5、7.6 mm 是美國氣象學會的定義；
# 0.5 以下叫「零星小雨」是本看板自訂的。
INTENS = [(7.6, '大雨'), (2.5, '中雨'), (0.5, '小雨'), (0.1, '零星小雨')]
REL = ['今天', '明天', '後天', '大後天']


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


def yr_day(hourly, blocks, md, next_md=None):
    """某地某天的 (白話描述, 色帶格子)。格子 = [起點, 小時數, mm, 是否 6 小時總量]。"""
    hrs = [(h, v or 0) for d, h, v in hourly if d == md]
    cells = [[h, 1, v, 0] for h, v in hrs]
    blk = []
    for d, h, n, v in blocks:
        if d == md:
            blk.append((h, n, v or 0))
            cells.append([h, min(n, 24 - h), v or 0, 1])
        elif next_md is None and h + n > 24:
            pass
    # 前一天開始、跨過午夜的 6 小時格：今天也畫出來（文字只在起始那天寫）
    for d, h, n, v in blocks:
        if d != md and h + n > 24 and _next(d) == md:
            cells.append([0, h + n - 24, v or 0, 1])
    groups = []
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
            ph = min(h for h, v in g if v == hi)
            amt += f'，{span(ph, ph + 1)}最大'
        parts.append(f'{span(a, b)}{intensity(hi)}（{amt}）')
    if hrs and not parts:
        text = '沒有雨（每小時都是 0）' if not blk else ''
    else:
        text = '；'.join(parts)
    if blk:
        start = blk[0][0]
        wet = [f'{span(h, h + n)} {_f(v)} mm' for h, n, v in blk if v >= 0.1]
        tail = f'{at(start)}以後只有每 6 小時的總量：' + ('、'.join(wet) if wet else '都是 0')
        if hrs and not parts:
            tail = f'{span(hrs[0][0], hrs[-1][0] + 1)}沒有雨；' + tail
        text = (text + '；' if text else '') + tail
    return text or '沒有預報', sorted(cells)


def _next(md):
    m, d = map(int, md.split('/'))
    t = dt.date(2000 if m != 2 or d != 29 else 2000, m, d) + dt.timedelta(days=1)
    return t.strftime('%m/%d')


def cwa_day(rows, md):
    """某地某天氣象署的 (白話描述, 色帶格子)。格子 = [起點, 小時數, 降雨機率, 天氣描述]。"""
    day = [r for r in rows if r['date'] == md]
    if not day:
        return '沒有預報', []
    cells = [[r['hour'], min(r['span'], 24 - r['hour']), r.get('pop') or 0, r.get('wx') or ''] for r in day]
    segs = []                                     # [起, 迄, 最低, 最高, 等級, 天氣描述集合]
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
    """判準（和雨量表一樣）：yr 日雨量 1 mm 以上帶傘；氣象署 50% 以上帶傘、30–40% 帶折傘；取較重的。"""
    top = max(pops) if pops else 0
    if (yr_mm is not None and yr_mm >= 1.0) or top >= 50:
        return '帶傘'
    if top >= 30:
        return '帶折傘'
    return '不用帶'


def days_for(snap):
    """第二版逐時區塊：[{date, label, rel, from_hour, rows: [...], dry: [...]}]。建議文字（advice）由判讀端補。"""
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
        rel = REL[(d - t0.date()).days] if (d - t0.date()).days < len(REL) else ''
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
            for nb in (d - dt.timedelta(days=1), d + dt.timedelta(days=1)):
                ov = dl.get(_md(nb))
                if yv is not None and ov is not None and yv + ov >= 30 and yv >= ov:
                    lv = '挪行程'
            if yv is not None and yv >= 30:
                lv = '挪行程'
            if lv == '不用帶':
                dry.append(SHORT[loc])
                continue
            yt, yc = yr_day(hourly.get(loc, []), blocks.get(loc, []), md)
            ct, cc = cwa_day(rows, md)
            key = (lv, yt, ct, str(yc), str(cc))
            g = groups.setdefault(key, {'locs': [], 'level': lv, 'yr': yt, 'cwa': ct,
                                        'yr_cells': yc, 'cwa_cells': cc,
                                        'yr_day': None if yv is None else round(yv, 1)})
            g['locs'].append(SHORT[loc])
        rows = []
        for g in groups.values():
            g['locs'] = '、'.join(g['locs'])
            rows.append(g)
        first = t0.hour if i == 0 else 0
        out.append({'date': md, 'label': f'{d.month}/{d.day}（{WD[d.weekday()]}）', 'rel': rel,
                    'from_hour': first, 'rows': rows, 'dry': dry})
    return out
