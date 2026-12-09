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
hours    從最新快照算出「三日內下雨時段（逐時）」表，寫進 report.json 的 outlook_hours
         （前四欄是程式算的，判讀端只補最後一欄「建議」；四欄完全相同的列會沿用上一版的建議）
check    查核 report.json：三張表逐格對照最新快照、星期、判讀條數、HTML 實體、render 結果
         結束碼 0：通過；1：有錯誤（逐項列出）
publish  render.py → 本機 commit report.json / report.html → push 到 GitHub（觸發 Pages 部署）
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
    """把逐時下雨時段表寫進 report.json。建議欄：前四欄和上一版一模一樣的列沿用，其餘留空讓判讀補。"""
    import json
    sys.path.insert(0, os.path.join(ROOT, 'analyze'))
    import hours as H
    path, snap = _latest_snap()
    if not snap.get('forecasts', {}).get('yr', {}).get('hourly'):
        print(f'{os.path.basename(path)} 沒有 yr 逐時資料（parser 8 以前的快照或 yr 抓取失敗）。'
              '逐時表照樣產生，yr 欄會寫「未涵蓋」，報告要據實說明。')
    rows, dates = H.rows_for(snap)
    rp = os.path.join(ROOT, 'report.json')
    rep = json.load(open(rp, encoding='utf-8'))
    old = {tuple(r[:4]): r[4] for r in rep.get('outlook_hours', {}).get('rows', []) if len(r) >= 5}
    out = [r + [old.get(tuple(r), '')] for r in rows]
    rep['outlook_hours'] = {'heading': H.HEADING, 'cols': H.COLS, 'rows': out}
    with open(rp, 'w', encoding='utf-8') as f:
        json.dump(rep, f, ensure_ascii=False, indent=2)
        f.write('\n')
    print(f"逐時表 {len(out)} 列（{dates[0]:%m/%d}–{dates[-1]:%m/%d}）已寫入 report.json 的 outlook_hours：")
    for r in out:
        print('  ' + ' ｜ '.join(r[:4]) + ' ｜ 建議：' + (r[4] or '（待補）'))
    todo = sum(1 for r in out if not r[4])
    print(f'建議欄待補 {todo} 列。前四欄不要改，改了 check 會報錯。' if todo else '建議欄都沿用上一版，請逐列確認仍然適用。')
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
        d = dt.date(int(snap['stamp'][:4]), int(md[:2]), int(md[3:]))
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
    exp_rows, _ = H.rows_for(snap)
    got_rows = rep.get('outlook_hours', {}).get('rows', [])
    if not got_rows:
        errs.append('沒有逐時下雨時段表（outlook_hours）：先跑 local_update.py hours')
    else:
        if len(got_rows) != len(exp_rows):
            errs.append(f'逐時表 {len(got_rows)} 列，快照算出來是 {len(exp_rows)} 列：重跑 local_update.py hours')
        for e_row, g_row in zip(exp_rows, got_rows):
            if [strip(c) for c in g_row[:4]] != e_row:
                errs.append(f'逐時表前四欄被改過或過期：應為 {e_row}，寫成 {g_row[:4]}（重跑 hours，不要手改）')
            elif len(g_row) < 5 or not strip(g_row[4]):
                errs.append(f'逐時表 {g_row[0]} {g_row[1]} 的「建議」欄是空的')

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
    if html.count('<table') != 3:
        errs.append(f"render 後表格 {html.count('<table')} 張，應為 3 張（雨量、逐時時段、氣溫）")
    if '&lt;' in html:
        errs.append('render 後出現被跳脫的標記（只接受 <b> <br> <m>）')

    counts = {k: html.count(v) for k, v in
              (('表格', '<table'), ('特報', 'class="alert'), ('詳細說明', 'class="more"'), ('過舊橫幅', '資料非即時'))}
    rows = (len(rep.get('outlook', {}).get('rows', [])), len(rep.get('outlook_extra', {}).get('rows', [])),
            len(got_rows))
    print(f"快照 {os.path.basename(snaps[-1])}｜判讀 {n} 條｜雨量表 {rows[0]} 列｜逐時表 {rows[2]} 列｜氣溫表 {rows[1]} 列"
          f"｜render：" + '、'.join(f'{k} {v}' for k, v in counts.items()) + f"｜預覽 {preview}")
    for w in warns:
        print('提醒：', w)
    for e in errs:
        print('錯誤：', e)
    print('查核通過' if not errs else f'查核未通過：{len(errs)} 項錯誤，改完再跑一次')
    return 0 if not errs else 1


def publish(message, message_file):
    if run([PY, os.path.join('analyze', 'render.py'), 'report.json', 'report.html']):
        print('render.py 失敗，不 commit。')
        return 2
    git('add', '--', *SITE)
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
        'hours': {0: '逐時表已寫入，補完建議欄再 check'},
        'check': {0: '查核通過', 1: '查核未通過，改完再跑一次'},
        'publish': {0: '完成', 2: 'render 或 commit 失敗', 3: 'push 失敗，commit 留在本機'},
    }[a.cmd]
    print(f"── {a.cmd} 結束碼 {rc}：{meaning.get(rc, '非預期的結束碼，回報後結束')}", flush=True)
    sys.exit(rc)
