#!/usr/bin/env python3
"""三日內下雨時段——從快照算出 report.json 的 outlook_hours：判斷後「幾點到幾點要帶傘」。

純函式，不讀寫檔案。由 local_update.py 的 hours（填寫）與 check（查核）、load.py 的摘要共用，
三處算出來的一定一樣。整個區塊都是程式照判準算的，判讀端不寫這一塊。

資料來源（fetch_v2.py parser 8 起）：
  forecasts.yr.hourly[地點]   = [[MM/DD, 時, mm], ...]         挪威氣象局（yr.no）逐時，約未來 60 小時（含 0）
  forecasts.yr.blocks[地點]   = [[MM/DD, 時, 小時數, mm], ...]  逐時涵蓋範圍之後的 6 小時預報
  forecasts.cwa_pop.by_loc    = [{date, hour, span, wx, pop, temp_c}, ...]
                                氣象署鄉鎮預報：前 24 筆每小時、之後每 3 小時，約 3 天

報告上 yr 一律稱「挪威氣象局」。時刻一律寫成「下午 1 點到晚上 8 點」：
起點是整點開始，終點是最後一個有雨的小時結束；yr 的「17 時 0.2」是 17:00–18:00 這一小時，寫成「下午 5–6 點」。

每小時的判斷（和雨量表的判準一致）：
  氣象署降雨機率 50% 以上 → 帶傘；30–40% → 帶折傘
  挪威氣象局那天合計 1 mm 以上、且這小時有雨（0.1 mm 以上）→ 帶傘；那天合計不到 1 mm → 不追蹤
  兩邊取較重的；前後都要帶、中間空檔 3 小時以內的算成同一段；
  緊接在帶傘前後、3 小時以內的帶折傘也併進帶傘（反正已經帶著傘）
那天有任何一小時要帶才列出來；其餘地點寫成一句「不用帶傘」。
"""
import datetime as dt

LOCS = ['台北市', '板橋區', '中和區', '土城區', '樹林區', '新竹市', '竹北市']
SHORT = {'台北市': '台北', '板橋區': '板橋', '中和區': '中和', '土城區': '土城',
         '樹林區': '樹林', '新竹市': '新竹', '竹北市': '竹北'}
WD = '一二三四五六日'
REL = ['今天', '明天', '後天', '大後天']
LV_NAME = {2: '帶傘', 1: '帶折傘'}
GAP = 3                     # 兩段要帶的時段之間，空檔在這個小時數以內就併成一段

HEADING = '三日內帶傘時段'
INTRO = '挪威氣象局與氣象署的預報判斷後，各地幾點到幾點要帶傘（判準見最下方「資料來源與方法」）。'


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


# ───────────────────────── 每地每天 ─────────────────────────

def hour_levels(hourly, blocks, day_mm, rows, md, from_hour):
    """這天 24 小時的判斷：2 帶傘、1 帶折傘、0 不用帶、None 已過或沒有預報。"""
    yr = {}
    for d, h, v in hourly:
        if d == md:
            yr[h] = v or 0
    for d, h, n, v in blocks:                      # 6 小時一格：整格同一個值
        for k in range(n):
            hh = h + k
            if d == md and hh < 24:
                yr.setdefault(hh, v or 0)
            elif hh >= 24 and _next(d) == md:
                yr.setdefault(hh - 24, v or 0)
    pop = {}
    for r in rows:
        if r['date'] == md:
            for k in range(r['span']):
                if r['hour'] + k < 24:
                    pop[r['hour'] + k] = r.get('pop') or 0
    wet_day = day_mm is not None and day_mm >= 1.0
    lv = []
    for h in range(24):
        if h < from_hour or (h not in yr and h not in pop):
            lv.append(None)
            continue
        x = 0
        p = pop.get(h, 0)
        if p >= 50:
            x = 2
        elif p >= 30:
            x = 1
        if wet_day and yr.get(h, 0) >= 0.1:
            x = 2
        lv.append(x)
    return _smooth(lv)


def _smooth(lv):
    """減少零碎時段，讓讀者看到的是「出門要不要帶」：
    1. 前後都要帶、中間空檔 GAP 小時以內 → 併成同一段（先併帶傘，再併帶折傘）
    2. 緊接在帶傘前後、GAP 小時以內的帶折傘 → 併進帶傘（反正已經帶著傘）"""
    lv = list(lv)
    for L in (2, 1):
        idx = [h for h, x in enumerate(lv) if x is not None and x >= L]
        for a, b in zip(idx, idx[1:]):
            gap = range(a + 1, b)
            if 0 < len(gap) <= GAP and all(lv[g] is not None for g in gap):
                for g in gap:
                    lv[g] = max(lv[g], L)
    for a, b in segments(lv, 1):
        touch = (a > 0 and lv[a - 1] == 2) or (b < 24 and lv[b] == 2)
        if touch and b - a <= GAP:
            for h in range(a, b):
                lv[h] = 2
    return lv


def segments(lv, L):
    """等級剛好是 L 的連續時段 [(起, 迄)]。"""
    out = []
    for h, x in enumerate(lv):
        if x == L:
            if out and out[-1][1] == h:
                out[-1][1] = h + 1
            else:
                out.append([h, h + 1])
    return [tuple(x) for x in out]


def _cells(lv):
    """色帶格子：[起, 小時數, 等級]，等級 -1 = 已過或沒有預報。"""
    out = []
    for h, x in enumerate(lv):
        x = -1 if x is None else x
        if out and out[-1][2] == x:
            out[-1][1] += 1
        else:
            out.append([h, 1, x])
    return out


def days_for(snap):
    """[{date, label, rel, rows: [{locs, level, lines, cells}], dry: [...]}]。
    level：挪行程／帶傘／帶折傘；lines：[[帶傘, 時段], [帶折傘, 時段]]。"""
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
            dl = daily.get(loc) or {}
            yv = dl.get(md)
            lv = hour_levels(hourly.get(loc, []), blocks.get(loc, []), yv, cwa.get(loc, []), md,
                             t0.hour if i == 0 else 0)
            top = max((x for x in lv if x is not None), default=0)
            if not top:
                dry.append(SHORT[loc])
                continue
            badge = LV_NAME[top]
            # 挪行程：單日 30 mm 以上，或和前後一天合計 30 mm 以上且這天是承載較多的那天
            if yv is not None:
                for nb in (d - dt.timedelta(days=1), d + dt.timedelta(days=1)):
                    ov = dl.get(_md(nb))
                    if yv >= 30 or (ov is not None and yv + ov >= 30 and yv >= ov):
                        badge = '挪行程'
            lines = [[LV_NAME[L], '、'.join(span(a, b) for a, b in segments(lv, L))]
                     for L in (2, 1) if segments(lv, L)]
            key = (badge, str(lines), str(_cells(lv)))
            g = groups.setdefault(key, {'locs': [], 'level': badge, 'lines': lines, 'cells': _cells(lv)})
            g['locs'].append(SHORT[loc])
        rows = []
        for g in groups.values():
            g['locs'] = '、'.join(g['locs'])
            rows.append(g)
        out.append({'date': md, 'label': f'{d.month}/{d.day}（{WD[d.weekday()]}）', 'rel': rel,
                    'rows': rows, 'dry': dry})
    return out


def digest_lines(days):
    """給 load.py 摘要用的純文字。"""
    out = []
    for d in days:
        out.append(f"{d['label']} {d['rel']}")
        for r in d['rows']:
            out.append(f"  {r['locs']}｜{r['level']}｜" + '；'.join(f'{a} {b}' for a, b in r['lines']))
        if d['dry']:
            out.append(f"  不用帶：{'、'.join(d['dry'])}")
    return out
