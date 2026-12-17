"""Парсер метрик Джилба для JavaScript."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

try:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
except ImportError:
    tk = None


# ─────────────── лексический анализ ───────────────

@dataclass(frozen=True)
class Token:
    kind: str
    value: str
    start: int
    end: int
    line: int
    nl_before: bool


TOKEN_RE = re.compile(
    r'(?P<TEMPLATE>`(?:\\[\s\S]|[^`\\])*`)'
    r'|(?P<STRING>"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\')'
    r'|(?P<NUMBER>(?:0[xX][0-9A-Fa-f_]+|0[bB][01_]+|0[oO][0-7_]+|'
    r'(?:\d[\d_]*\.\d[\d_]*|\.\d[\d_]*|\d[\d_]*)(?:[eE][+-]?\d[\d_]*)?))'
    r'|(?P<OP>===|!==|>>>|<<=|>>=|\*\*=|=>|\.\.\.|'
    r'==|!=|<=|>=|&&|\|\||\+\+|--|\+=|-=|\*=|/=|%=|&=|\|=|\^=|<<|>>|\*\*|\?\?|\?\.)'
    r'|(?P<IDENT>[A-Za-z_$][A-Za-z0-9_$]*)'
    r'|(?P<SYMBOL>[()\[\]{}+\-*/%=<>!&|^~?:.,;])'
    r'|(?P<WS>\s+)'
    r'|(?P<OTHER>.)'
)


def scan_template(src: str, start: int) -> int:
    j = start + 1
    while j < len(src):
        ch = src[j]
        if ch == "\\":
            j += 2
        elif ch == "`":
            return j + 1
        else:
            j += 1
    return j


def strip_comments(code: str) -> str:
    out, i, state = [], 0, "code"
    while i < len(code):
        ch, pair = code[i], code[i:i + 2]
        if state == "template":
            out.append(ch)
            if ch == "\\" and i + 1 < len(code):
                out.append(code[i + 1]); i += 2
            elif ch == "`":
                state = "code"; i += 1
            else:
                i += 1
            continue
        if state == "string":
            out.append(ch)
            if ch == "\\" and i + 1 < len(code):
                out.append(code[i + 1]); i += 2
            elif ch in ('"', "'"):
                state = "code"; i += 1
            else:
                i += 1
            continue
        if state == "block":
            if pair == "*/":
                state = "code"; i += 2
            else:
                if ch == "\n":
                    out.append("\n")
                i += 1
            continue
        if ch == "`":
            out.append(ch); i += 1; state = "template"
        elif ch in ('"', "'"):
            out.append(ch); i += 1; state = "string"
        elif pair == "//":
            i += 2
            while i < len(code) and code[i] != "\n":
                i += 1
        elif pair == "/*":
            state = "block"; i += 2
        else:
            out.append(ch); i += 1
    return "".join(out)


def tokenize(source: str) -> list[Token]:
    tokens, pos, line, nl = [], 0, 1, False
    while pos < len(source):
        if source[pos] == "`":
            end = scan_template(source, pos)
            tokens.append(Token("TEMPLATE", source[pos:end], pos, end, line, nl))
            nl = False; pos = end
            continue
        m = TOKEN_RE.match(source, pos)
        if not m:
            pos += 1; continue
        kind, text = m.lastgroup, m.group()
        if kind == "WS":
            if "\n" in text:
                nl = True
                line += text.count("\n")
        elif kind != "OTHER":
            tokens.append(Token(kind, text, m.start(), m.end(), line, nl))
            nl = False
            line += text.count("\n")
        pos = m.end()
    return tokens


# ─────────────── синтаксический анализ ───────────────

MODIFIERS = {"async", "await", "yield", "static", "get", "set"}
LABEL_REF = {"return", "break", "continue", "this", "super", "throw"}
CONT_PREV = {
    "+", "-", "*", "/", "%", "=", "==", "!=", "===", "!==", "<=", ">=", "&&", "||", ".",
    "?.", "??", ":", "?", ",", "(", "[", "=>", "+=", "-=", "*=", "/=", "%=", "!", "&", "|",
    "^", "~", "in", "of", "instanceof", "new", "typeof", "delete", "void",
}
CONT_NEXT = {".", "?.", "??", "&&", "||", "instanceof", "in", "of"}
ASSIGN_OPS = {"=", "+=", "-=", "*=", "/=", "%=", "++", "--", "<<=", ">>=", ">>>=", "&=", "|=", "^="}


@dataclass
class Condition:
    kind: str
    line: int
    level: int
    code: str


@dataclass
class OperatorItem:
    kind: str
    line: int
    code: str
    pos: int


@dataclass
class JilbResult:
    conditions: list[Condition] = field(default_factory=list)
    items: list[OperatorItem] = field(default_factory=list)

    @property
    def operators(self) -> int:
        return len(self.items)

    @property
    def CL(self) -> int:
        return len(self.conditions)

    @property
    def cl(self) -> float:
        return self.CL / self.operators if self.operators else 0.0

    @property
    def cli(self) -> int:
        return max((c.level for c in self.conditions), default=0)


class JsAnalyzer:
    def __init__(self, source: str) -> None:
        self.lines = source.splitlines()
        self.t = tokenize(strip_comments(source))
        self.n = len(self.t)
        self.p = 0
        self.res = JilbResult()

    def val(self, k: int = 0):
        i = self.p + k
        return self.t[i].value if 0 <= i < self.n else None

    def line_text(self, tok: Token) -> str:
        return self.lines[tok.line - 1].strip() if tok.line - 1 < len(self.lines) else ""

    def add_op(self, kind: str, tok: Token) -> None:
        self.res.items.append(OperatorItem(kind, tok.line, self.line_text(tok), tok.start))

    def register(self, kind: str, tok: Token, level: int) -> None:
        self.res.conditions.append(Condition(kind, tok.line, level, self.line_text(tok)))
        group = {"for": "цикл", "for-in": "цикл", "for-of": "цикл",
                 "while": "цикл", "do-while": "цикл"}.get(kind, "условие")
        label = "ветка case" if kind == "case" else kind
        self.add_op(f"{group} ({label})", tok)

    def add_simple(self, start: int, kind: str | None = None) -> None:
        if self.p <= start:
            return
        if kind is None:
            first = self.t[start].value
            if first in ("let", "const", "var"):
                kind = "объявление переменной"
            elif first in ("return", "break", "continue", "throw"):
                kind = f"переход ({first})"
            else:
                kind = "вызов / выражение"
                depth = 0
                for tk_ in self.t[start:self.p]:
                    if tk_.value in ("(", "[", "{"):
                        depth += 1
                    elif tk_.value in (")", "]", "}"):
                        depth -= 1
                    elif depth == 0 and tk_.value in ASSIGN_OPS:
                        kind = "присваивание"
                        break
        self.add_op(kind, self.t[start])

    def skip_group(self) -> None:
        depth = 0
        while self.p < self.n:
            v = self.t[self.p].value
            if v in ("(", "["):
                depth += 1
            elif v in (")", "]"):
                depth -= 1
                if depth <= 0:
                    self.p += 1
                    return
            self.p += 1

    def close_brace(self) -> None:
        if self.val() == "}":
            self.p += 1

    @staticmethod
    def ends_statement(prev: Token, nxt: Token) -> bool:
        return prev.value not in CONT_PREV and nxt.value not in CONT_NEXT

    def run(self) -> JilbResult:
        while self.p < self.n:
            before = self.p
            self.statement(0)
            if self.p == before:
                self.p += 1
        self.res.conditions.sort(key=lambda c: c.line)
        self.res.items.sort(key=lambda i: i.pos)
        return self.res

    def block(self, level: int) -> None:
        while self.p < self.n and self.val() != "}":
            before = self.p
            self.statement(level)
            if self.p == before:
                self.p += 1

    def body(self, level: int) -> None:
        if self.val() == "{":
            self.p += 1
            self.block(level)
            self.close_brace()
        else:
            self.statement(level)

    def statement(self, level: int) -> None:
        if self.p >= self.n:
            return
        tok = self.t[self.p]
        v = tok.value

        if v in (";", "}"):
            self.p += 1
            return

        # ИСПРАВЛЕНИЕ: Обработка блоков { ... }
        if v == "{":
            self.p += 1
            self.block(level)
            self.close_brace()
            return

        if tok.kind == "IDENT" and self.val(1) == ":" and v not in LABEL_REF \
                and self.t[self.p + 1].start == tok.end:
            self.p += 2
            return self.statement(level)
        if v in MODIFIERS and self.p + 1 < self.n and self.t[self.p + 1].kind in ("IDENT", "OP"):
            self.p += 1
            return self.statement(level)
        if v in ("import", "export"):
            while self.p < self.n and not self.t[self.p].nl_before:
                self.p += 1
            return
        if v == "function":
            return self.function(level)
        if v in ("class", "const", "let", "var"):
            start = self.p
            self.scan_expr(level)
            self.add_simple(start)
            return
        if v == "if":
            return self.if_stmt(level, "if")
        if v == "for":
            return self.for_stmt(level)
        if v == "while":
            self.p += 1
            if self.val() == "(":
                self.skip_group()
            self.register("while", tok, level)
            return self.body(level + 1)
        if v == "do":
            self.p += 1
            self.body(level + 1)
            if self.val() == "while":
                wtok = self.t[self.p]
                self.p += 1
                if self.val() == "(":
                    self.skip_group()
                self.register("do-while", wtok, level)
                if self.val() == ";":
                    self.p += 1
            return
        if v == "switch":
            return self.switch(level)
        if v == "try":
            self.p += 1
            self.body(level)
            while self.val() in ("catch", "finally"):
                is_catch = self.val() == "catch"
                self.p += 1
                if is_catch and self.val() == "(":
                    self.skip_group()
                self.body(level)
            return

        start = self.p
        self.scan_expr(level)
        self.add_simple(start)

    def function(self, level: int) -> None:
        self.p += 1
        if self.p < self.n and self.t[self.p].kind == "IDENT":
            self.p += 1
        if self.val() == "(":
            self.skip_group()
        while self.p < self.n:
            if self.val() == "{":
                self.p += 1
                self.block(level)
                self.close_brace()
                return
            if self.val() == ";":
                self.p += 1
                return
            self.p += 1

    def if_stmt(self, level: int, kind: str) -> None:
        tok = self.t[self.p]
        self.p += 1
        if self.val() == "(":
            self.skip_group()
        self.register(kind, tok, level)
        self.body(level + 1)
        if self.val() == "else":
            self.p += 1
            if self.val() == "if":
                self.if_stmt(level + 1, "else if")
            else:
                self.body(level + 1)

    def for_stmt(self, level: int) -> None:
        tok = self.t[self.p]
        self.p += 1
        if self.val() == "await":
            self.p += 1
        if self.val() == "(":
            j, depth, sub = self.p + 1, 0, None
            while j < self.n:
                v = self.t[j].value
                if v in ("(", "["):
                    depth += 1
                elif v in (")", "]"):
                    if depth == 0:
                        break
                    depth -= 1
                elif depth == 0 and v in ("in", "of"):
                    sub = v; break
                elif depth == 0 and v == ";":
                    break
                j += 1
            self.skip_group()
            kind = {"in": "for-in", "of": "for-of"}.get(sub, "for")
            self.register(kind, tok, level)
            return self.body(level + 1)
        self.register("for", tok, level)
        return self.body(level + 1)

    def switch(self, level: int) -> None:
        self.p += 1
        if self.val() == "(":
            self.skip_group()
        if self.val() != "{":
            return
        self.p += 1
        idx = 0
        while self.p < self.n and self.val() != "}":
            if self.val() == "case":
                tok = self.t[self.p]
                self.p += 1
                depth = 0
                while self.p < self.n:
                    v = self.val()
                    if v in ("(", "["):
                        depth += 1
                    elif v in (")", "]"):
                        depth -= 1
                    elif v == ":" and depth == 0:
                        break
                    elif v == "}" and depth <= 0:
                        break
                    self.p += 1
                if self.val() == ":":
                    self.p += 1
                self.register("case", tok, level + idx)
                idx += 1
            elif self.val() == "default":
                self.p += 1
                if self.val() == ":":
                    self.p += 1
            else:
                before = self.p
                self.statement(level + idx)
                if self.p == before:
                    self.p += 1
        self.close_brace()

    def scan_expr(self, level: int, stop_comma: bool = False) -> None:
        depth = 0
        start = self.p
        prev = None
        while self.p < self.n:
            tok = self.t[self.p]
            v = tok.value
            if depth == 0:
                if self.p > start and tok.nl_before and self.ends_statement(prev, tok):
                    break
                if v in (";", "}", "else", "case", "default", "{"):
                    break
                if v == "," and stop_comma:
                    break
            if v in (")", "]"):
                if depth == 0:
                    break
                depth -= 1
            elif v in ("(", "["):
                depth += 1
            elif v == "{":
                self.lambda_(level)
                prev = self.t[self.p - 1]
                continue
            elif v == "if":
                self.if_expr(level, "if")
                prev = self.t[self.p - 1]
                continue
            elif v == "switch":
                self.switch(level)
                prev = self.t[self.p - 1]
                continue
            prev = tok
            self.p += 1

    def lambda_(self, level: int) -> None:
        self.p += 1
        self.block(level)
        self.close_brace()

    def if_expr(self, level: int, kind: str) -> None:
        tok = self.t[self.p]
        self.p += 1
        if self.val() == "(":
            self.skip_group()
        self.register(kind, tok, level)
        self.branch(level + 1)
        if self.val() == "else":
            self.p += 1
            if self.val() == "if":
                self.if_expr(level + 1, "else if")
            else:
                self.branch(level + 1)

    def branch(self, level: int) -> None:
        if self.val() == "{":
            self.p += 1
            self.block(level)
            self.close_brace()
        else:
            self.scan_expr(level, stop_comma=True)


def analyze(source: str) -> JilbResult:
    return JsAnalyzer(source).run()


# ─────────────── графический интерфейс ───────────────

class JilbJsApp(tk.Tk if tk else object):
    def __init__(self) -> None:
        if tk is None:
            raise RuntimeError("Tkinter недоступен.")
        super().__init__()
        self.title("Jilb Metrics Analyzer — JavaScript")
        self.geometry("1440x780")
        self.minsize(1000, 600)
        self._build()

    def _build(self) -> None:
        bar = ttk.Frame(self, padding=8)
        bar.pack(fill=tk.X)
        ttk.Button(bar, text="Загрузить JS", command=self.load).pack(side=tk.LEFT)
        ttk.Button(bar, text="Посчитать", command=self.calc).pack(side=tk.LEFT, padx=6)
        ttk.Button(bar, text="Сбросить", command=self.reset).pack(side=tk.LEFT)

        split = ttk.PanedWindow(self, orient=tk.HORIZONTAL)
        split.pack(fill=tk.BOTH, expand=True, padx=8, pady=(0, 8))

        left = ttk.LabelFrame(split, text="Код JavaScript", padding=4)
        left.rowconfigure(0, weight=1); left.columnconfigure(0, weight=1)
        self.editor = tk.Text(left, wrap=tk.NONE, font=("Consolas", 11), undo=True)
        sy = ttk.Scrollbar(left, orient=tk.VERTICAL, command=self.editor.yview)
        sx = ttk.Scrollbar(left, orient=tk.HORIZONTAL, command=self.editor.xview)
        self.editor.configure(yscrollcommand=sy.set, xscrollcommand=sx.set)
        self.editor.grid(row=0, column=0, sticky="nsew")
        sy.grid(row=0, column=1, sticky="ns")
        sx.grid(row=1, column=0, sticky="ew")
        split.add(left, weight=1)

        right = ttk.Frame(split)
        right.rowconfigure(0, weight=1); right.columnconfigure(0, weight=1)
        nb = ttk.Notebook(right)
        nb.grid(row=0, column=0, sticky="nsew")

        cond_tab = ttk.Frame(nb, padding=3)
        ops_tab = ttk.Frame(nb, padding=3)
        nb.add(cond_tab, text="Условия и циклы (CL)")
        nb.add(ops_tab, text="Операторы (N)")

        self.cond_tbl = self._table(
            cond_tab, ("n", "kind", "line", "level", "code"),
            {"n": "№", "kind": "Тип", "line": "Строка", "level": "Ур.", "code": "Код"},
            {"n": 36, "kind": 96, "line": 56, "level": 46, "code": 360})
        self.ops_tbl = self._table(
            ops_tab, ("n", "kind", "line", "code"),
            {"n": "№", "kind": "Вид оператора", "line": "Строка", "code": "Код"},
            {"n": 40, "kind": 180, "line": 56, "code": 380})

        info = ttk.LabelFrame(right, text="Метрики Джилба", padding=6)
        info.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        self.info = tk.StringVar(value="Нажмите «Посчитать» для анализа.")
        ttk.Label(info, textvariable=self.info, justify=tk.LEFT,
                  font=("Segoe UI", 10)).pack(anchor="w")
        split.add(right, weight=1)

        self.status = tk.StringVar(value="Загрузите .js-файл или вставьте код и нажмите «Посчитать».")
        ttk.Label(self, textvariable=self.status, padding=(10, 6)).pack(fill=tk.X)

    def _table(self, parent, cols, heads, widths):
        parent.rowconfigure(0, weight=1); parent.columnconfigure(0, weight=1)
        t = ttk.Treeview(parent, columns=cols, show="headings", height=20)
        for c in cols:
            t.heading(c, text=heads[c])
            t.column(c, width=widths[c],
                     anchor=tk.W if c in ("kind", "code") else tk.CENTER)
        sy = ttk.Scrollbar(parent, orient=tk.VERTICAL, command=t.yview)
        sx = ttk.Scrollbar(parent, orient=tk.HORIZONTAL, command=t.xview)
        t.configure(yscrollcommand=sy.set, xscrollcommand=sx.set)
        t.grid(row=0, column=0, sticky="nsew")
        sy.grid(row=0, column=1, sticky="ns")
        sx.grid(row=1, column=0, sticky="ew")
        return t

    def load(self) -> None:
        path = filedialog.askopenfilename(
            title="Выберите JavaScript-файл",
            filetypes=[("JavaScript", "*.js"), ("Все файлы", "*.*")])
        if not path:
            return
        for enc in ("utf-8", "utf-8-sig", "cp1251"):
            try:
                with open(path, "r", encoding=enc) as f:
                    src = f.read()
                self.editor.delete("1.0", tk.END)
                self.editor.insert("1.0", src)
                self.status.set(f"Загружено: {path}")
                return
            except UnicodeDecodeError:
                continue
            except OSError as e:
                messagebox.showerror("Ошибка", str(e))
                return
        messagebox.showerror("Ошибка", "Не удалось определить кодировку.")

    def calc(self) -> None:
        src = self.editor.get("1.0", tk.END)
        if not src.strip():
            messagebox.showwarning("Нет кода", "Введите код или загрузите .js-файл.")
            return
        r = analyze(src)
        self.cond_tbl.delete(*self.cond_tbl.get_children())
        self.ops_tbl.delete(*self.ops_tbl.get_children())
        for i, c in enumerate(r.conditions, 1):
            self.cond_tbl.insert("", tk.END, values=(i, c.kind, c.line, c.level, c.code))
        for i, it in enumerate(r.items, 1):
            self.ops_tbl.insert("", tk.END, values=(i, it.kind, it.line, it.code))
        self.info.set(
            f"Абсолютная сложность  CL  = {r.CL}\n"
            f"Число операторов       N   = {r.operators}\n"
            f"Относительная сложность cl = CL / N = {r.CL} / {r.operators} = {r.cl:.3f}\n"
            f"Макс. уровень вложенности CLI = {r.cli}"
        )
        self.status.set(f"CL={r.CL}, N={r.operators}, cl={r.cl:.3f}, CLI={r.cli}")

    def reset(self) -> None:
        self.editor.delete("1.0", tk.END)
        self.cond_tbl.delete(*self.cond_tbl.get_children())
        self.ops_tbl.delete(*self.ops_tbl.get_children())
        self.info.set("Нажмите «Посчитать» для анализа.")
        self.status.set("Загрузите .js-файл или вставьте код и нажмите «Посчитать».")


if __name__ == "__main__":
    JilbJsApp().mainloop()
