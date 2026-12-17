#!/usr/bin/env python3
"""Парсер метрик сложности потока данных (спен, метрика Чепина) для JavaScript."""
import re
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

KEYWORDS = {
    'break', 'case', 'catch', 'class', 'const', 'continue', 'debugger', 'default', 'delete',
    'do', 'else', 'export', 'extends', 'finally', 'for', 'function', 'if', 'import', 'in',
    'instanceof', 'new', 'return', 'super', 'switch', 'this', 'throw', 'try', 'typeof', 'var',
    'void', 'while', 'with', 'yield', 'let', 'static', 'async', 'await', 'true', 'false',
    'null', 'undefined'}
INPUT_NAMES = {'prompt', 'readline', 'question', 'readlineSync', 'readFileSync', 'argv'}
ASSIGN = {'=', '+=', '-=', '*=', '/=', '%=', '**=', '<<=', '>>=', '>>>=', '&=', '|=', '^=',
          '&&=', '||=', '??='}
OPEN, CLOSE = {'(', '[', '{'}, {')', ']', '}'}
OPS = re.compile(r'>>>=|\.\.\.|===|!==|\*\*=|<<=|>>=|>>>|&&=|\|\|=|\?\?=|=>|==|!=|<=|>=|&&|\|\||'
                 r'\?\?|\+\+|--|\+=|-=|\*=|/=|%=|&=|\|=|\^=|<<|>>|\*\*|\?\.|.')


def tokenize(src):
    toks, i, n, line = [], 0, len(src), 1
    while i < n:
        c = src[i]
        if c == '\n':
            line += 1; i += 1; continue
        if c.isspace():
            i += 1; continue
        if src.startswith('//', i):
            j = src.find('\n', i); i = n if j < 0 else j; continue
        if src.startswith('/*', i):
            j = src.find('*/', i + 2); j = n if j < 0 else j + 2
            line += src.count('\n', i, j); i = j; continue
        if c in '"\'':
            j = i + 1
            while j < n and src[j] != c and src[j] != '\n':
                j += 2 if src[j] == '\\' else 1
            toks.append(('str', src[i:j + 1], line)); i = j + 1; continue
        if c == '`':
            j, inner = i + 1, []
            while j < n and src[j] != '`':
                if src[j] == '\\':
                    j += 2; continue
                if src.startswith('${', j):
                    k, d = j + 2, 1
                    while k < n and d:
                        d += (src[k] == '{') - (src[k] == '}'); k += 1
                    inner.append(src[j + 2:k - 1]); j = k; continue
                j += 1
            toks.append(('str', '`', line))
            for e in inner:
                toks.append(('op', '(', line))
                toks.extend((t, s, line) for t, s, _ in tokenize(e))
                toks.append(('op', ')', line))
            line += src.count('\n', i, j); i = j + 1; continue
        if c == '/':
            p = toks[-1] if toks else None
            if p is None or (p[0] == 'op' and p[1] not in (')', ']', '}')) or \
                    (p[0] == 'kw' and p[1] in ('return', 'typeof', 'case')):
                j, cls = i + 1, False
                while j < n and src[j] != '\n' and (cls or src[j] != '/'):
                    if src[j] == '\\': j += 1
                    elif src[j] == '[': cls = True
                    elif src[j] == ']': cls = False
                    j += 1
                j += 1
                while j < n and src[j].isalpha(): j += 1
                toks.append(('str', 'regex', line)); i = j; continue
        m = re.compile(r'\d[\w.]*|\.\d+').match(src, i)
        if m:
            toks.append(('num', m.group(), line)); i = m.end(); continue
        m = re.compile(r'[A-Za-z_$][\w$]*').match(src, i)
        if m:
            w = m.group()
            toks.append(('kw' if w in KEYWORDS else 'id', w, line)); i = m.end(); continue
        m = OPS.match(src, i)
        toks.append(('op', m.group(), line)); i = m.end()
    return toks


def analyze(src):
    """Возвращает (спен, сумма спена, полная метрика, метрика ввода/вывода, разбивка по функциям).
    Идентификаторы различаются по областям видимости (функциям)."""
    T = tokenize(src)
    n = len(T)
    v = lambda i: T[i][1] if 0 <= i < n else None
    ty = lambda i: T[i][0] if 0 <= i < n else None

    def match(i):
        d = 0
        for j in range(i, n):
            if T[j][0] == 'op':
                if T[j][1] in OPEN: d += 1
                elif T[j][1] in CLOSE:
                    d -= 1
                    if d == 0: return j
        return n - 1

    def stmt_end(i):
        d = 0
        for j in range(i, n):
            t, s, l = T[j]
            if t == 'op':
                if s in OPEN: d += 1
                elif s in CLOSE:
                    if d == 0: return j
                    d -= 1
                elif d == 0 and s in (';', ','): return j
            if d == 0 and j > i and l > T[j - 1][2]:
                pt, ps = T[j - 1][0], T[j - 1][1]
                prev_end = pt in ('id', 'num', 'str', 'kw') or (pt == 'op' and ps in CLOSE)
                if prev_end and t in ('id', 'num', 'str', 'kw') and s not in ('in', 'of', 'instanceof'):
                    return j
        return n

    def has_input(a, b):
        return any(T[k][0] == 'id' and T[k][1] in INPUT_NAMES for k in range(a, min(b, n)))

    # ---------- области видимости: функции ----------
    scopes = []  # (начало, конец, имя)

    def arrow_start(i):
        if v(i - 1) == ')':
            d, k = 0, i - 1
            while k >= 0:
                if v(k) == ')': d += 1
                elif v(k) == '(':
                    d -= 1
                    if d == 0: return k
                k -= 1
            return None
        return i - 1 if ty(i - 1) == 'id' else None

    def fn_name(start, nm):
        if nm: return nm
        return v(start - 2) if v(start - 1) == '=' and ty(start - 2) == 'id' else 'λ'

    for i, (t, s, _) in enumerate(T):
        if t == 'kw' and s == 'function':
            j, nm = i + 1, None
            if v(j) == '*': j += 1
            if ty(j) == 'id': nm = v(j); j += 1
            if v(j) == '(':
                c = match(j); b = c + 1
                scopes.append((j, match(b) if v(b) == '{' else c, fn_name(i, nm)))
        elif t == 'op' and s == '=>':
            st = arrow_start(i)
            if st is None: continue
            b = i + 1
            end = match(b) if v(b) == '{' and ty(b) == 'op' else stmt_end(b)
            scopes.append((st, end, fn_name(st, None)))

    def chain(i):
        c = [k for k, (a, b, _) in enumerate(scopes) if a <= i <= b]
        c.sort(key=lambda k: -scopes[k][0])
        return c + [-1]

    info, order, decl_idx = {}, [], set()

    def decl(k, **kw):
        key = (chain(k)[0], T[k][1])
        if key not in info:
            info[key] = dict(param=False, mod=False, input=False, func=False, module=False)
            order.append(key)
        info[key].update(kw); decl_idx.add(k)
        return key

    def params(op):
        c, d, expect = match(op), 0, True
        for k in range(op + 1, c):
            t, s, _ = T[k]
            if t == 'op' and s in OPEN: d += 1
            elif t == 'op' and s in CLOSE: d -= 1
            elif d == 0 and t == 'op' and s == ',': expect = True
            elif d == 0 and expect and t == 'id':
                decl(k, param=True); expect = False

    # ---------- проход 1: объявления ----------
    for i, (t, s, _) in enumerate(T):
        if t == 'kw' and s in ('let', 'const', 'var'):
            j = i + 1
            while j < n:
                if ty(j) == 'id':
                    key = decl(j)
                    e = stmt_end(j + 1)
                    if v(j + 1) == '=':
                        if v(j + 2) in ('function', 'require') or any(v(k) == '=>' for k in range(j + 2, e)):
                            info[key]['func'] = True
                            if v(j + 2) == 'require': info[key]['module'] = True
                        elif has_input(j + 2, e): info[key]['input'] = True
                        else: info[key]['mod'] = True
                    elif v(j + 1) in ('of', 'in'):
                        info[key]['mod'] = True
                    j = e
                elif v(j) in ('{', '['):
                    c = match(j)
                    for k in range(j, c):
                        if ty(k) == 'id' and v(k + 1) != ':': info[decl(k)]['mod'] = True
                    j = stmt_end(c + 1)
                else:
                    break
                if v(j) == ',': j += 1; continue
                break
        elif t == 'kw' and s == 'function':
            j = i + 1
            if v(j) == '*': j += 1
            if ty(j) == 'id': decl(j, func=True); j += 1
            if v(j) == '(': params(j)
        elif t == 'kw' and s == 'catch' and v(i + 1) == '(':
            params(i + 1)
        elif t == 'op' and s == '=>':
            st = arrow_start(i)
            if st is not None:
                if v(i - 1) == ')': params(st)
                else: decl(i - 1, param=True)

    # ---------- проход 2: вхождения (для спена) ----------
    key_at, occ_idx = {}, {k: [] for k in order}
    for i, (t, s, _) in enumerate(T):
        if t != 'id' or v(i - 1) in ('.', '?.'): continue
        if v(i + 1) == ':' and v(i - 1) in ('{', ','): continue
        for sid in chain(i):
            if (sid, s) in info:
                key_at[i] = (sid, s); occ_idx[(sid, s)].append(i); break
    spen = [(k, len(occ_idx[k]) - 1) for k in order if not info[k]['module']]
    total = sum(x for _, x in spen)

    # ---------- проход 3: модификации, управление, ввод/вывод ----------
    control, output, returned = set(), set(), set()
    ids_in = lambda a, b: {key_at[k] for k in range(a, b) if k in key_at}

    for k in order:
        for i in occ_idx[k]:
            if i in decl_idx: continue
            q = i + 1
            while v(q) == '[':
                q = match(q) + 1
            nxt = v(q)
            if nxt in ASSIGN:
                e = stmt_end(q + 1)
                if nxt == '=' and q == i + 1 and has_input(q + 1, e): info[k]['input'] = True
                else: info[k]['mod'] = True
            elif nxt in ('++', '--') or v(i - 1) in ('++', '--'):
                info[k]['mod'] = True

    for i, (t, s, _) in enumerate(T):
        if t == 'kw' and s in ('if', 'while', 'switch') and v(i + 1) == '(':
            control |= ids_in(i + 2, match(i + 1))
        elif t == 'kw' and s == 'for' and v(i + 1) == '(':
            c, d, semis = match(i + 1), 0, []
            for k in range(i + 2, c):
                if ty(k) == 'op' and v(k) in OPEN: d += 1
                elif ty(k) == 'op' and v(k) in CLOSE: d -= 1
                elif d == 0 and v(k) == ';': semis.append(k)
            if len(semis) == 2:
                control |= ids_in(semis[0] + 1, semis[1])
            elif not semis and any(v(k) in ('of', 'in') for k in range(i + 2, c)):
                control |= ids_in(i + 2, c)      # for-in / for-of: заголовок управляет циклом
        elif t == 'op' and s == '?':
            d, k = 0, i - 1
            while k >= 0:
                tk_, sk = T[k][0], T[k][1]
                if tk_ == 'op' and sk in CLOSE: d += 1
                elif tk_ == 'op' and sk in OPEN:
                    if d == 0: break
                    d -= 1
                elif d == 0 and (sk in (';', ',') or sk in ASSIGN or sk == 'return'):
                    break
                k -= 1
            control |= ids_in(k + 1, i)
        elif t == 'kw' and s == 'return':
            returned |= ids_in(i + 1, stmt_end(i + 1))
        elif t in ('id', 'kw') and s in ('console', 'alert', 'document', 'process', 'print'):
            k = i + 1
            while k < n and k < i + 6 and v(k) != '(' and (v(k) == '.' or ty(k) == 'id'):
                k += 1
            if v(k) == '(' and (s in ('alert', 'print') or k > i + 1):
                output |= ids_in(k + 1, match(k))

    def classify(keys):
        g = {'P': [], 'M': [], 'C': [], 'T': []}
        for k in keys:
            f = info[k]
            if len(occ_idx[k]) <= 1: g['T'].append(k)
            elif k in control: g['C'].append(k)
            elif f['mod']: g['M'].append(k)
            else: g['P'].append(k)
        return g

    label = lambda k: k[1] if k[0] < 0 else f'{scopes[k[0]][2]}.{k[1]}'
    conv = lambda g: {x: [label(k) for k in g[x]] for x in g}
    variables = [k for k in order if not info[k]['func']]
    # ввод: параметры функций и значения из prompt/readline; вывод: return и console.log и т.п.
    io_keys = [k for k in variables if k in output or k in returned or info[k]['input'] or info[k]['param']]
    per = []
    for sid in sorted({k[0] for k in variables}, key=lambda s: (s < 0, scopes[s][0] if s >= 0 else 0)):
        per.append((scopes[sid][2] if sid >= 0 else '(вне функций)',
                    conv(classify([k for k in variables if k[0] == sid])),
                    conv(classify([k for k in io_keys if k[0] == sid]))))
    return [(label(k), x) for k, x in spen], total, conv(classify(variables)), conv(classify(io_keys)), per


def q_num(g):
    return g['P'].__len__() + 2 * len(g['M']) + 3 * len(g['C']) + 0.5 * len(g['T'])


def q_value(g):
    p, m, c, t = (len(g[k]) for k in 'PMCT')
    q = p + 2 * m + 3 * c + 0.5 * t
    f = lambda x: f'{x:g}'.replace('.', ',')
    return f'Q = 1*{p} + 2*{m} + 3*{c} + 0,5*{t} = {f(q)}'


SAMPLE = """
"""


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title('Метрики потока данных (JavaScript)')
        self.geometry('1150x950')
        bar = ttk.Frame(self); bar.pack(fill='x', padx=6, pady=4)
        ttk.Button(bar, text='Открыть файл…', command=self.open_file).pack(side='left')
        ttk.Button(bar, text='Рассчитать метрики', command=self.run).pack(side='left', padx=6)
        pw = ttk.PanedWindow(self, orient='vertical'); pw.pack(fill='both', expand=True, padx=6)
        top = ttk.Frame(pw)
        self.text = tk.Text(top, wrap='none', font=('Consolas', 11), undo=True, height=14)
        sb = ttk.Scrollbar(top, command=self.text.yview); self.text['yscrollcommand'] = sb.set
        sb.pack(side='right', fill='y'); self.text.pack(fill='both', expand=True)
        self.text.insert('1.0', SAMPLE)
        self.text.bind('<Control-KeyPress>', self.hotkeys)
        pw.add(top, weight=3)
        bottom = ttk.Frame(pw); pw.add(bottom, weight=2)
        ttk.Label(bottom, text='Таблица 1 – Спен программы').pack(anchor='w')
        f1 = ttk.Frame(bottom); f1.pack(fill='x')
        self.t1 = ttk.Treeview(f1, show='headings', height=2)
        hs = ttk.Scrollbar(f1, orient='horizontal', command=self.t1.xview)
        self.t1['xscrollcommand'] = hs.set
        self.t1.pack(fill='x'); hs.pack(fill='x')
        ttk.Label(bottom, text='Таблица 2 – Метрики Чепина программы').pack(anchor='w', pady=(8, 0))
        cols = ('g', 'full', 'io')
        self.t2 = ttk.Treeview(bottom, columns=cols, show='headings', height=7)
        for c, h, w in zip(cols, ('Группа переменных', 'Полная метрика Чепина',
                                  'Метрика Чепина ввода/вывода'), (190, 380, 380)):
            self.t2.heading(c, text=h); self.t2.column(c, width=w, anchor='w')
        self.t2.pack(fill='x')
        ttk.Label(bottom, text='Таблица 3 – Метрики Чепина по функциям').pack(anchor='w', pady=(8, 0))
        c3 = ('f', 'P', 'M', 'C', 'T', 'qf', 'qi')
        self.t3 = ttk.Treeview(bottom, columns=c3, show='headings', height=9)
        for c, h, w in zip(c3, ('Функция', 'P', 'M', 'C', 'T', 'Q (полная)', 'Q (ввод/вывод)'),
                           (120, 150, 150, 250, 50, 90, 110)):
            self.t3.heading(c, text=h); self.t3.column(c, width=w, anchor='w')
        self.t3.pack(fill='both', expand=True)

    def hotkeys(self, e):
        # Работает при любой раскладке (в т.ч. русской): определяем клавишу по коду
        keys = {55: 'v', 54: 'c', 53: 'x', 38: 'a', 86: 'v', 67: 'c', 88: 'x', 65: 'a'}
        k = keys.get(e.keycode)
        if k == 'v':
            try: self.text.delete('sel.first', 'sel.last')
            except tk.TclError: pass
            self.text.event_generate('<<Paste>>')
        elif k == 'c': self.text.event_generate('<<Copy>>')
        elif k == 'x': self.text.event_generate('<<Cut>>')
        elif k == 'a': self.text.tag_add('sel', '1.0', 'end-1c')
        else: return None
        return 'break'

    def open_file(self):
        p = filedialog.askopenfilename(filetypes=[('JavaScript', '*.js *.mjs'), ('Все файлы', '*.*')])
        if p:
            with open(p, encoding='utf-8', errors='replace') as f:
                self.text.delete('1.0', 'end'); self.text.insert('1.0', f.read())
            self.run()

    def run(self):
        try:
            spen, total, full, io, per = analyze(self.text.get('1.0', 'end'))
        except Exception as e:
            messagebox.showerror('Ошибка', str(e)); return
        cols = [s for s, _ in spen] + ['Суммарный спен']
        self.t1['columns'] = cols
        for c in cols:
            self.t1.heading(c, text=c); self.t1.column(c, width=max(70, 9 * len(c)), anchor='center')
        self.t1.delete(*self.t1.get_children())
        self.t1.insert('', 'end', values=[x for _, x in spen] + [total])
        self.t2.delete(*self.t2.get_children())
        names = {'P': 'Р – вводимые', 'M': 'М – модифицируемые',
                 'C': 'С – управляющие', 'T': 'Т – паразитные'}
        short = lambda g, k: ', '.join(x.split('.')[-1] for x in g[k]) or '--'
        for k in 'PMCT':
            self.t2.insert('', 'end', values=(names[k], short(full, k), short(io, k)))
        cnt = lambda g: ', '.join(f'{k.lower()} = {len(g[k])}' for k in 'PMCT')
        self.t2.insert('', 'end', values=('Количество', cnt(full), cnt(io)))
        self.t2.insert('', 'end', values=('Метрика Чепина', q_value(full), q_value(io)))
        self.t3.delete(*self.t3.get_children())
        fmt = lambda x: f'{x:g}'.replace('.', ',')
        for name, f, i in per:
            self.t3.insert('', 'end', values=(name, *(short(f, k) for k in 'PMCT'),
                                              fmt(q_num(f)), fmt(q_num(i))))
        self.t3.insert('', 'end', values=('ВСЕГО', *(len(full[k]) for k in 'PMCT'),
                                          fmt(q_num(full)), fmt(q_num(io))))


if __name__ == '__main__':
    App().mainloop()
