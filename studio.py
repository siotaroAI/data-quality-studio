"""CSV整理と検品レポート。Python標準ライブラリのみ。外部通信なし。"""
import argparse
import csv
import hashlib
import html
import io
import json
from pathlib import Path
from datetime import datetime

MAX_BYTES = 10 * 1024 * 1024

def read_csv(path, encoding='utf-8-sig'):
    path = Path(path)
    if path.stat().st_size > MAX_BYTES:
        raise ValueError('このサンプルは10MB以下のCSVに対応しています。')
    raw = path.read_bytes()
    text = raw.decode(encoding, errors='strict')
    reader = csv.reader(io.StringIO(text, newline=''), strict=True)
    headers = next(reader, None)
    if not headers or any(not h.strip() for h in headers) or len(set(headers)) != len(headers):
        raise ValueError('見出しは空欄なし・重複なしで指定してください。見出しは自動変更しません。')
    rows = []
    for number, row in enumerate(reader, start=1):
        if len(row) != len(headers):
            raise ValueError(f'データ行{number}の列数が一致しません。推測で修復せず処理を中止しました。')
        rows.append(row)
    return headers, rows, hashlib.sha256(raw).hexdigest()

def analyze(headers, rows, trim=False, deduplicate=False):
    clean, changes, issues, duplicates = [], [], [], []
    seen = {}
    for number, original in enumerate(rows, start=1):
        row = [cell.strip() if trim else cell for cell in original]
        for column, (before, after) in enumerate(zip(original, row)):
            if before != after:
                changes.append([number, headers[column], before, after, '前後の空白除去'])
            if not after.strip():
                issues.append([number, headers[column], '空欄（自動補完しません）'])
        key = tuple(row)
        if key in seen:
            duplicates.append([number, seen[key], '除外' if deduplicate else '保持'])
            if deduplicate:
                continue
        else:
            seen[key] = number
        clean.append(row)
    return dict(headers=headers, source_rows=rows, rows=clean, changes=changes, issues=issues, duplicates=duplicates,
                summary=dict(input_rows=len(rows), output_rows=len(clean), changed_cells=len(changes),
                             blank_cells=len(issues), duplicate_rows=len(duplicates), removed_rows=len(rows)-len(clean)),
                options=dict(trim=trim, deduplicate=deduplicate))

def safe_cell(value):
    value = str(value)
    # 表計算ソフトで数式として解釈される値は、閲覧用CSVだけ無効化。
    return "'" + value if value.lstrip().startswith(('=', '+', '-', '@')) or value.startswith(('\t','\r','\n')) else value

def write_csv(path, headers, rows, safe=False):
    with Path(path).open('x', encoding='utf-8-sig', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow([safe_cell(v) for v in headers] if safe else headers)
        writer.writerows([[safe_cell(v) for v in row] for row in rows] if safe else rows)

def report_html(result, source_name):
    escape = lambda value: html.escape(str(value), quote=True)
    def table(headers, rows):
        head = ''.join(f'<th>{escape(h)}</th>' for h in headers)
        body = ''.join('<tr>'+''.join(f'<td>{escape(v)}</td>' for v in row)+'</tr>' for row in rows[:100])
        return f'<div class="scroll"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>' if rows else '<p class="empty">該当なし</p>'
    stats = [('入力行数','input_rows'),('出力行数','output_rows'),('空白除去セル','changed_cells'),('空欄セル','blank_cells'),('重複行','duplicate_rows'),('除外行','removed_rows')]
    cards = ''.join(f'<div class="card"><span>{label}</span><strong>{result["summary"][key]}</strong></div>' for label,key in stats)
    options = result['options']
    return f'''<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"><title>検品レポート | Data Quality Studio</title>
<style>body{{margin:0;background:#eff3f8;color:#182a40;font:15px/1.7 system-ui,sans-serif}}main{{max-width:1120px;margin:auto;padding:40px 24px}}header{{background:#142b45;color:white;padding:36px;border-radius:18px}}.tag{{font-size:12px;letter-spacing:.15em;color:#91d8cf}}h1{{font-size:32px;margin:8px 0}}header p{{color:#cfdeec}}.cards{{display:grid;grid-template-columns:repeat(3,1fr);gap:16px;margin:24px 0}}.card,section{{background:white;padding:24px;border-radius:12px;border:1px solid #dce4ed}}.card span{{display:block;color:#506279}}.card strong{{font-size:38px;color:#146b65}}section{{margin:20px 0}}h2{{font-size:20px}}.scroll{{overflow:auto}}table{{width:100%;border-collapse:collapse;font-size:13px}}th,td{{padding:12px;text-align:left;border-bottom:1px solid #e2e8ef;white-space:pre-wrap;overflow-wrap:anywhere;max-width:360px}}th{{background:#f1f5f9}}code{{overflow-wrap:anywhere}}.empty{{color:#58716d}}footer{{font-size:12px;color:#536476}}@media(max-width:600px){{.cards{{grid-template-columns:repeat(2,1fr)}}main{{padding:16px}}header{{padding:24px}}h1{{font-size:25px}}}}@media print{{body{{background:white}}section{{break-inside:avoid}}}}</style></head><body><main>
<header><div class="tag">LOCAL DATA WORKFLOW / AUDIT REPORT</div><h1>データを整える。変更を見える化する。</h1><p>Data Quality Studio — {escape(source_name)}</p><p>前後空白除去：{'有効' if options['trim'] else '無効'} ／ 完全一致の重複除外：{'有効' if options['deduplicate'] else '無効'}</p></header>
<div class="cards">{cards}</div>
<section><h2>処理のルール</h2><p>重複は、選択した空白処理後の全列一致で判定。除外時は最初の行を残します。空欄は埋めません。金額・日付・先頭ゼロ・全角半角を推測で変えません。</p><p>行番号は見出しを除くデータレコード番号です。各表は最大100件を表示し、全件はCSVに出力しています。空欄・変更数は除外前の全入力行を対象に集計しています。</p></section>
<section><h2>整理前</h2>{table(result['headers'],result['source_rows'])}</section>
<section><h2>整理後</h2>{table(result['headers'],result['rows'])}</section>
<section><h2>変更履歴</h2>{table(['入力行','列名','変更前','変更後','理由'],result['changes'])}</section>
<section><h2>空欄チェック</h2>{table(['入力行','列名','確認事項'],result['issues'])}</section>
<section><h2>重複チェック</h2>{table(['入力行','最初の一致行','処理'],result['duplicates'])}</section>
<footer>このレポートはローカル処理で生成。外部送信なし。元CSVのSHA-256：<code>{result.get('source_sha256','')}</code><br>レポートには入力データが含まれます。実データのレポートを公開しないでください。</footer></main></body></html>'''

def process(source, output, encoding='utf-8-sig', trim=False, deduplicate=False):
    headers, rows, digest = read_csv(source, encoding)
    result = analyze(headers, rows, trim, deduplicate)
    result['source_sha256'] = digest
    output = Path(output)
    # 既存フォルダには一切書かない。元ファイルも書き換えない。
    output.mkdir(parents=True, exist_ok=False)
    write_csv(output/'cleaned.csv', headers, result['rows'])
    write_csv(output/'cleaned-excel-safe.csv', headers, result['rows'], safe=True)
    write_csv(output/'changes.csv', ['入力行','列名','変更前','変更後','理由'], result['changes'], safe=True)
    write_csv(output/'issues.csv', ['入力行','列名','確認事項'], result['issues'], safe=True)
    write_csv(output/'duplicates.csv', ['入力行','最初の一致行','処理'], result['duplicates'], safe=True)
    (output/'summary.json').write_text(json.dumps({k:result[k] for k in ['summary','options','source_sha256']},ensure_ascii=False,indent=2),encoding='utf-8')
    (output/'report.html').write_text(report_html(result, Path(source).name),encoding='utf-8')
    return result

def gui():
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
    import webbrowser
    root = tk.Tk()
    root.title('Data Quality Studio | 自主制作サンプル')
    root.geometry('640x440')
    frame = ttk.Frame(root, padding=24); frame.pack(fill='both',expand=True)
    ttk.Label(frame,text='Data Quality Studio',font=('',22,'bold')).pack(anchor='w')
    ttk.Label(frame,text='CSV整理・検品・変更履歴を、ローカルで。').pack(anchor='w',pady=(0,18))
    source = tk.StringVar(); encoding = tk.StringVar(value='utf-8-sig')
    trim = tk.BooleanVar(value=False); dedup = tk.BooleanVar(value=False)
    def choose():
        selected = filedialog.askopenfilename(filetypes=[('CSV','*.csv')])
        if selected: source.set(selected)
    ttk.Button(frame,text='CSVを選択',command=choose).pack(anchor='w')
    ttk.Label(frame,textvariable=source,wraplength=580).pack(anchor='w',pady=8)
    ttk.Combobox(frame,textvariable=encoding,values=['utf-8-sig','cp932'],state='readonly').pack(anchor='w')
    ttk.Checkbutton(frame,text='セル前後の空白を取り除く',variable=trim).pack(anchor='w',pady=(12,0))
    ttk.Checkbutton(frame,text='全列が一致する重複行を除外する',variable=dedup).pack(anchor='w')
    ttk.Label(frame,text='元ファイルは変更しません。空欄・金額・日付の推測補完はしません。',wraplength=580).pack(anchor='w',pady=12)
    def execute():
        if not source.get(): return messagebox.showerror('CSV未選択','先にCSVを選んでください。')
        parent = filedialog.askdirectory(title='出力先の親フォルダを選択')
        if not parent: return
        output = Path(parent)/('report-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
        try:
            process(source.get(), output, encoding.get(), trim.get(), dedup.get())
            webbrowser.open((output/'report.html').resolve().as_uri())
            messagebox.showinfo('完了',f'出力先：{output}\n表計算ソフトでは cleaned-excel-safe.csv を使用してください。')
        except (ValueError,OSError,UnicodeError,csv.Error) as error:
            messagebox.showerror('処理できませんでした',str(error))
    ttk.Button(frame,text='検品レポートを作成',command=execute).pack(anchor='w',pady=6)
    root.mainloop()

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--gui',action='store_true')
    parser.add_argument('--input'); parser.add_argument('--output')
    parser.add_argument('--encoding',choices=['utf-8-sig','cp932'],default='utf-8-sig')
    parser.add_argument('--trim',action='store_true'); parser.add_argument('--deduplicate',action='store_true')
    args = parser.parse_args()
    if args.gui: gui()
    elif not args.input or not args.output: parser.error('--input と --output、または --gui を指定してください')
    else:
        try:
            result = process(args.input,args.output,args.encoding,args.trim,args.deduplicate)
            print(json.dumps(result['summary'],ensure_ascii=False))
        except (ValueError,OSError,UnicodeError,csv.Error) as error:
            parser.exit(1,f'{error}\n')
