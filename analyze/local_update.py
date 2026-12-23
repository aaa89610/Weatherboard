#!/usr/bin/env python3
"""本機更新的固定步驟。判讀（改寫 report.json）夾在 prepare 與 publish 之間，
由 Claude 本機排程負責；這支只做不需要判斷的部分。

    本機（Windows）：C:/repos/Weatherboard/.venv/Scripts/python.exe C:/repos/Weatherboard/analyze/local_update.py prepare
    雲端（Linux）  ：python3 analyze/local_update.py prepare
    （digest、check、publish -F <commit 訊息檔> 同樣寫法；不必先 cd，最後一行會印出結束碼）

prepare  git pull → fetch_v2.py 抓取 → load.py --check
         結束碼 0：有新快照，要判讀；1：沒有新資料，跳過；2：pull 或抓取失敗
digest   load.py 的跨時間摘要，附上前 3 輪判讀紀錄，寫進暫存目錄的 weatherboard_digest.txt
         （Windows：%USERPROFILE%/AppData/Local/Temp/；Linux：/tmp/）
         （UTF-8；全文約 50 KB，超過 Bash 工具的輸出上限，所以不直接印出）
hours    從最新快照算出「三日內帶傘時段」，寫進 report.json 的 outlook_hours
         （判斷後的帶傘／帶折傘時段，整塊都是程式照判準算的，判讀端不寫）
check    查核 report.json：三張表逐格對照最新快照、星期、判讀條數、HTML 實體、render 結果
         結束碼 0：通過；1：有錯誤（逐項列出）
publish  render.py → 存檔 archive/ → 本機 commit report.json / report.html / 存檔 → push 到 GitHub（觸發 Pages 部署）
         存檔：每輪一個檔案 archive/YYYY-MM/YYYYMMDDTHHMM.json，記下兩家逐時預報、實測、天氣型態欄位與帶傘判斷，
         之後用來驗證準確率、校正判準（data/ 不上 GitHub，雲端每輪的快照只有這份存檔會留下來）
         結束碼 0：完成或沒有變更；2：render 或 commit 失敗；
         3：push 失敗（commit 留在本機，下次一起推）

報告本機也看得到（report.html）；每一版報告與判讀紀錄（commit 訊息）都在 git 歷史裡，
下一輪判讀靠 `git log` 延續判準。data/ 與 history/ 只存在本機磁碟（.gitignore），不推上 GitHub。
commit 身分：本機用 Weatherboard Bot 的 noreply 身分；雲端排程沿用 session 的 Claude 身分。
"""
import argparse, os, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable
SITE = ['report.json', 'report.html']
# digest 全文約 50 KB，超過 Bash 工具的輸出上限；寫到固定檔案讓排程用 Read 工具讀。
# Windows（本機排程）：路徑用完整使用者名稱（TEMP 是 8.3 短名），才對得上 settings.json 的
# Read 允許規則，這條路徑不要改。其他系統（雲端排程跑在 Linux）：沒有 AppData，用系統暫存目錄。
if os.name == 'nt':
    TMPDIR = os.path.join(os.path.expanduser('~'), 'AppData', 'Local', 'Temp')
else:
    TMPDIR = tempfile.gettempdir()
DIGEST = os.path.join(TMPDIR, 'weatherboard_digest.txt')
# 本機：用 Weatherboard Bot 的 noreply 身分，不帶出本機的 git 帳號與信箱。
# 雲端排程：沿用 session 已設好的 Claude 身分——雲端的 hook 要求 commit 作者是 Claude，
# 用 Bot 身分會被要求改作者，推上 main 之後再改就得強推。
if os.environ.get('CLAUDE_CODE_REMOTE'):
    BOT = []
else:
    BOT = ['-c', 'user.name=Weatherboard Bot', '-c', 'user.email=aaa89610@users.noreply.github.com']

# 子程序一律 UTF-8；git 憑證缺失時立刻失敗，不要在排程裡卡在登入視窗
ENV = dict(os.environ, PYTHONUTF8='1', PYTHONIOENCODING='utf-8',
           GCM_INTERACTIVE='never', GIT_TERMINAL_PROMPT='0')


def run(args):
    print('$', ' '.join(args), flush=True)
    return subprocess.run(args, cwd=ROOT, env=ENV).returncode


def git(*args):
    return run(['git', *args])


def prepare():
    if git('pull', '--rebase', '--autostash', 'origin', 'main'):
        print('git pull 失敗，本次不更新。')
        return 2
    if run([PY, os.path.join('analyze', 'fetch_v2.py')]):
        print('抓取失敗（一站都沒抓到），本次不更新。')
        return 2
    return run([PY, os.path.join('analyze', 'load.py'), '--check'])


def digest():
    os.makedirs(TMPDIR, exist_ok=True)
    with open(DIGEST, 'w', encoding='utf-8') as f:
        rc = subprocess.run([PY, os.path.join('analyze', 'load.py')], cwd=ROOT, env=ENV,
                            stdout=f, stderr=subprocess.STDOUT).returncode
        # 前幾輪的判讀紀錄（判準、待辦）在 commit 訊息裡，一併附上，
        # 排程就不必自己 cd 進來跑 git——那會觸發每次都要人工確認的安全詢問
        f.write('\n── 前 3 輪判讀紀錄（git log）──\n')
        f.flush()
        subprocess.run(['git', '--no-pager', 'log', '-3', '--format=%n=== %h %ad%n%B',
                        '--date=format:%Y-%m-%d %H:%M', '--grep=^判讀 [0-9]'],
                       cwd=ROOT, env=ENV, stdout=f, stderr=subprocess.STDOUT)
    n = sum(1 for _ in open(DIGEST, encoding='utf-8'))
    print(f"摘要 {n} 行已寫入 {DIGEST.replace(os.sep, '/')}\n"
          '用 Read 工具讀全文（一次讀不完就用 offset / limit 分段），不要用 cat、grep、wc。')
    return rc


LOC_COLS = [('台北市',), ('板橋區', '中和區'), ('土城區', '樹林區'), ('新竹市', '竹北市')]
TEMP_COLS = ['台北市', '板橋區', '新竹市']          # 新北四區以板橋為代表；新竹與竹北合併一欄


def _latest_snap():
    import glob, json
    snaps = sorted(glob.glob(os.path.join(ROOT, 'data', 'v2', '2*.json')))
    return snaps[-1], json.load(open(snaps[-1], encoding='utf-8'))


def hours():
    """把「三日內帶傘時段」寫進 report.json。整塊都是程式照判準算的，判讀端不必補、也不要改。"""
    import json
    sys.path.insert(0, os.path.join(ROOT, 'analyze'))
    import hours as H
    path, snap = _latest_snap()
    if not snap.get('forecasts', {}).get('yr', {}).get('hourly'):
        print(f'{os.path.basename(path)} 沒有挪威氣象局（yr）逐時資料（parser 8 以前的快照或 yr 抓取失敗）：'
              '帶傘時段只靠氣象署算，報告要據實說明。')
    days = H.days_for(snap)
    rp = os.path.join(ROOT, 'report.json')
    rep = json.load(open(rp, encoding='utf-8'))
    rep['outlook_hours'] = {'heading': H.HEADING, 'intro': H.INTRO, 'days': days}
    with open(rp, 'w', encoding='utf-8') as f:
        json.dump(rep, f, ensure_ascii=False, indent=2)
        f.write('\n')
    print(f"三日內帶傘時段已寫入 report.json 的 outlook_hours（{len(days)} 天）：")
    for line in H.digest_lines(days):
        print('  ' + line)
    print('這一塊不必補也不要改；判讀重點（findings）、副標提到帶傘時段時，照這裡的時段寫。')
    return 0


def _round(x):
    from decimal import Decimal, ROUND_HALF_UP
    return int(Decimal(str(x)).quantize(Decimal('1'), ROUND_HALF_UP))


def check():
    """查核 report.json 與最新快照是否一致。每次判讀後必跑，免得排程自己臨時寫檢查程式。

    錯誤（結束碼 1）：source_stamp、三張表逐格數值、星期、判讀條數、HTML 實體、render 結果。
    提醒（不算錯）：上一版報告的時刻仍出現在內文——若是刻意對照可以保留。
    """
    import datetime as dt, glob, json, re
    sys.path.insert(0, os.path.join(ROOT, 'analyze'))
    import render

    snaps = sorted(glob.glob(os.path.join(ROOT, 'data', 'v2', '2*.json')))
    snap = json.load(open(snaps[-1], encoding='utf-8'))
    rep = json.load(open(os.path.join(ROOT, 'report.json'), encoding='utf-8'))
    yr = snap['forecasts']['yr']
    errs, warns = [], []
    wd = '一二三四五六日'
    strip = lambda c: re.sub(r'</?b>', '', c).strip()
    mm = lambda v: '0' if v == 0 else f'{v:.1f}'

    if rep.get('source_stamp') != snap['stamp']:
        errs.append(f"source_stamp 是 {rep.get('source_stamp')}，最新快照是 {snap['stamp']}")

    def date_ok(label, where):
        md, w = label.split()
        y = int(snap['stamp'][:4]) + (1 if int(md[:2]) < int(snap['stamp'][5:7]) else 0)   # 跨年：12 月快照的 01/01 屬於明年
        d = dt.date(y, int(md[:2]), int(md[3:]))
        if wd[d.weekday()] != w:
            errs.append(f'{where} {md} 星期應為「{wd[d.weekday()]}」，寫成「{w}」')
        return md

    for row in rep.get('outlook', {}).get('rows', []):
        md = date_ok(row[0], '雨量表')
        try:
            exp = [' / '.join(mm(yr['by_loc'][l][md]) for l in grp) for grp in LOC_COLS]
        except KeyError:
            errs.append(f'雨量表 {md}：快照裡沒有這一天'); continue
        got = [strip(c) for c in row[1:5]]
        if exp != got:
            errs.append(f'雨量表 {md}：應為 {exp}，寫成 {got}')

    t = yr.get('temp_c', {})
    for row in rep.get('outlook_extra', {}).get('rows', []):
        md = date_ok(row[0], '氣溫表')
        try:
            exp = [f"{_round(t[l][md]['min'])} – {_round(t[l][md]['max'])}" for l in TEMP_COLS]
        except KeyError:
            errs.append(f'氣溫表 {md}：快照裡沒有這一天'); continue
        got = [strip(c) for c in row[1:4]]
        if exp != got:
            errs.append(f'氣溫表 {md}：應為 {exp}，寫成 {got}')

    import hours as H
    oh = rep.get('outlook_hours', {})
    got_days = oh.get('days') or []
    got_rows = [r for d in got_days for r in d.get('rows', [])]
    if not got_days:
        errs.append('沒有「三日內帶傘時段」（outlook_hours.days）：先跑 local_update.py hours')
    elif (got_days != json.loads(json.dumps(H.days_for(snap)))
          or oh.get('heading') != H.HEADING or oh.get('intro') != H.INTRO):
        errs.append('三日內帶傘時段被改過或過期（這一塊全由程式產生）：重跑 local_update.py hours')

    # 氣象署逐時「有降雨描述」的地區逐地列出：判讀提到地區時常漏掉其中幾地（例如中和）
    for loc, hrs in (snap.get('forecasts', {}).get('cwa_pop', {}).get('by_loc') or {}).items():
        wet = [h for h in hrs if '雨' in (h.get('wx') or '') or (h.get('pop') or 0) >= 30]
        if wet:
            spans = '、'.join(f"{h['date']} {h['hour']:02d}時 {h['wx']} {h['pop']}%" for h in wet)
            warns.append(f'氣象署逐時有降雨描述：{loc} {spans}（內文提到地區時請逐地對照）')

    n = len(rep.get('findings', []))
    if not 3 <= n <= 5:
        errs.append(f'判讀 {n} 條，應為 3–5 條')
    for f in rep.get('findings', []):
        if not f.get('call'):
            errs.append(f"判讀「{f.get('title', '')}」沒有 call（卡片主文）")
    if 'terrain' in rep:
        errs.append('report.json 不要放 terrain 欄位')

    text = json.dumps(rep, ensure_ascii=False)
    ents = sorted(set(re.findall(r'&[a-zA-Z#0-9]+;', text)))
    if ents:
        errs.append(f'內文有 HTML 實體 {ents}，請改成中文字')

    try:
        prev = json.loads(subprocess.run(['git', 'show', 'HEAD:report.json'], cwd=ROOT,
                                         capture_output=True, env=ENV).stdout.decode('utf-8'))
        pst = prev.get('source_stamp', '')
        old_times = {pst[11:16]} | set(re.findall(r'\d\d:\d\d', ' '.join(map(str, prev.get('chips', [])))))
        for tm in sorted(x for x in old_times if x):
            for m in re.finditer(re.escape(tm), text):
                warns.append(f'上一版的時刻 {tm} 仍出現：…{text[max(0, m.start() - 25):m.end() + 15]}…')
    except Exception as e:                                   # noqa: BLE001
        warns.append(f'讀不到上一版報告，跳過舊時刻掃描（{type(e).__name__}）')

    html = render.render(rep)
    preview = os.path.join(TMPDIR, 'weatherboard_preview.html')
    open(preview, 'w', encoding='utf-8').write(html)
    if html.count('<table') != 2:
        errs.append(f"render 後表格 {html.count('<table')} 張，應為 2 張（雨量、氣溫）")
    if html.count('class="hrow"') != len(got_rows):
        errs.append('render 後三日內帶傘時段的卡片數和 outlook_hours 對不上')

    # 報告用字：yr 一律寫「挪威氣象局」；時刻寫成「下午 1 點到晚上 8 點」，不要寫「13–20 時」
    vis = json.dumps({k: v for k, v in rep.items() if k != 'outlook_hours'}, ensure_ascii=False)
    for m in re.finditer(r'折傘', vis):
        errs.append(f'帶傘不再分折傘（氣象署 30% 以上就寫帶傘）：…{vis[max(0, m.start() - 15):m.end() + 10]}…')
    for m in re.finditer(r'(?<![A-Za-z])yr(?!\.no)', vis):
        errs.append(f'報告內文出現「yr」，請寫成「挪威氣象局」：…{vis[max(0, m.start() - 15):m.end() + 15]}…')
    for m in re.finditer(r'\d{1,2}\s*(?:[–-]\s*\d{1,2}\s*)?時(?!間|段|刻|候|雨|速)', vis):
        if vis[max(0, m.start() - 1)] in '小每':
            continue
        errs.append(f'時刻請寫成「下午 1 點到晚上 8 點」這種說法：…{vis[max(0, m.start() - 15):m.end() + 10]}…')
    if '&lt;' in html:
        errs.append('render 後出現被跳脫的標記（只接受 <b> <br> <m>）')

    counts = {k: html.count(v) for k, v in
              (('表格', '<table'), ('特報', 'class="alert'), ('詳細說明', 'class="more"'), ('過舊橫幅', '資料非即時'))}
    rows = (len(rep.get('outlook', {}).get('rows', [])), len(rep.get('outlook_extra', {}).get('rows', [])),
            len(got_rows))
    print(f"快照 {os.path.basename(snaps[-1])}｜判讀 {n} 條｜雨量表 {rows[0]} 列｜帶傘時段 {rows[2]} 張卡｜氣溫表 {rows[1]} 列"
          f"｜render：" + '、'.join(f'{k} {v}' for k, v in counts.items()) + f"｜預覽 {preview}")
    for w in warns:
        print('提醒：', w)
    for e in errs:
        print('錯誤：', e)
    print('查核通過' if not errs else f'查核未通過：{len(errs)} 項錯誤，改完再跑一次')
    return 0 if not errs else 1


def archive():
    """把這一輪的預報、實測、帶傘判斷存成 archive/YYYY-MM/YYYYMMDDTHHMM.json。回傳路徑；失敗回 None。

    只存七地相關的部分、不縮排，一輪約數十 KB。檔案寫過就不再改（同一輪重跑 publish 會覆蓋成同樣內容）。
    """
    import json
    path, snap = _latest_snap()
    rep = json.load(open(os.path.join(ROOT, 'report.json'), encoding='utf-8'))
    if rep.get('source_stamp') != snap.get('stamp'):
        print(f"存檔略過：report.json 的 source_stamp {rep.get('source_stamp')} 和最新快照 {snap.get('stamp')} 不同")
        return None
    fc = snap.get('forecasts', {})
    yr = fc.get('yr', {})
    sp = snap.get('spatial', {})
    obs = snap.get('obs', {})
    rec = {
        'stamp': snap['stamp'], 'obs_time': obs.get('time'),
        'source': snap.get('meta', {}).get('source'), 'parser': snap.get('meta', {}).get('parser'),
        # 實測：七地代表站／環域最大／有雨站數，加上全部測站的 now、p1h、p10
        'obs': {loc: [e.get('rep'), e.get('env_max'), e.get('wet')] for loc, e in sp.get('envelope', {}).items()},
        'stations': {k: [v.get('now'), v.get('p1h'), v.get('p10')] for k, v in (obs.get('stations') or {}).items()},
        'terrain': {k: sp.get('terrain', {}).get(k) for k in ('separation', 'orographic_ratio')},
        'track': sp.get('track', {}).get('confidence'),
        'warnings': [[w.get('title'), w.get('issued'), w.get('areas_ours')] for w in snap.get('warnings', [])],
        # 挪威氣象局：逐日、逐時雨量、6 小時格、逐時天氣（氣溫、濕度、露點、風向、風速、氣壓、雲量）
        'yr': {k: yr.get(k) for k in ('issued', 'by_loc', 'hourly', 'blocks', 'hourly_wx', 'temp_c')},
        # 氣象署鄉鎮預報：每筆 date、hour、span、pop、wx、temp_c（parser 9 起多 rh、wind_ms、wind_dir）
        'cwa': {k: fc.get('cwa_pop', {}).get(k) for k in ('issued', 'by_loc')},
        # 這一輪的帶傘判斷（每地每天的色帶格子）
        'judged': [{'date': d['date'], 'dry': d['dry'],
                    'rows': [[r['locs'], r['level'], r['cells']] for r in d['rows']]}
                   for d in rep.get('outlook_hours', {}).get('days', [])],
    }
    t = snap['stamp']
    rel = os.path.join('archive', t[:7], t[:16].replace('-', '').replace(':', '') + '.json')
    full = os.path.join(ROOT, rel)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, 'w', encoding='utf-8') as f:
        json.dump(rec, f, ensure_ascii=False, separators=(',', ':'))
    print(f'存檔 {rel}（{os.path.getsize(full) // 1024} KB）')
    return rel


def publish(message, message_file):
    if run([PY, os.path.join('analyze', 'render.py'), 'report.json', 'report.html']):
        print('render.py 失敗，不 commit。')
        return 2
    try:
        saved = archive()
    except Exception as e:                                   # noqa: BLE001
        saved = None
        print(f'存檔失敗（{type(e).__name__}: {e}），報告照常發布')
    git('add', '--', *SITE, *([saved] if saved else []))
    if git('diff', '--cached', '--quiet') == 0:
        print('report 沒有變更，不 commit。')
    else:
        msg = ['-F', message_file] if message_file else ['-m', message]
        if git(*BOT, 'commit', *msg):
            return 2
    # 沒有新 commit 也要推：上一輪 push 失敗留在本機的 commit 會在這裡補推
    for _ in range(2):
        if git('push', 'origin', 'main') == 0:
            return 0
        git('pull', '--rebase', 'origin', 'main')
    print('push 失敗：commit 已留在本機，下次 publish 會一起推上去。'
          '若是憑證問題，請在終端機手動執行一次 git push 完成 GitHub 登入。')
    return 3


if __name__ == '__main__':
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('prepare')
    sub.add_parser('digest')
    sub.add_parser('hours')
    sub.add_parser('check')
    p = sub.add_parser('publish')
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument('-m', dest='message')
    g.add_argument('-F', dest='message_file')
    a = ap.parse_args()
    rc = {'prepare': prepare, 'digest': digest, 'hours': hours, 'check': check,
          'publish': lambda: publish(a.message, a.message_file)}[a.cmd]()
    # 結束碼直接印在最後一行：排程不必在指令後面接 `; echo $?`——
    # 含 $? 的指令每次都會跳出只能「Allow once」的詢問，無人值守時就卡住
    meaning = {
        'prepare': {0: '有新快照，繼續判讀', 1: '沒有新資料，本次跳過', 2: 'pull 或抓取失敗，本次不更新'},
        'digest': {0: '完成'},
        'hours': {0: '帶傘時段已寫入'},
        'check': {0: '查核通過', 1: '查核未通過，改完再跑一次'},
        'publish': {0: '完成', 2: 'render 或 commit 失敗', 3: 'push 失敗，commit 留在本機'},
    }[a.cmd]
    print(f"── {a.cmd} 結束碼 {rc}：{meaning.get(rc, '非預期的結束碼，回報後結束')}", flush=True)
    sys.exit(rc)
