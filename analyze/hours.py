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
