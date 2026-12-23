#!/usr/bin/env python3
"""breakdown — the lines of a ГФО opened into finer rows: the tables of the приложение (notes.py).

The rows of a table are reporting/data/notes-rows.csv. A row names the lines of the баланс or the ОПР it takes from and,
where a line has several rows, the accounts or the words in a name that tell which (an account's name or its analytic's).
A client's own rule wins. What a line shows in thousands is the ГФО's and is never rounded again: the exact amounts of its
rows share it by the largest remainder, so every table gives its line in both years; one that does not is an error.

What the exports of a year do not hold:
  the year before, in the ОПР   they have its balances and not its costs by kind. A row that is a line of its own has last
                                year's ОПР; the others take last year's приложение (last), or an amount somebody typed
                                (typed), or stay open (None);
  the part after one year       is known for the bank and the leasing together: the leasing's part is proposed, then typed.

A table: {"id", "rows": [{"id", "kind": „“ / „-“ (a part of the row above) / „=“ (the sum), "text", "values": [thousands or
None], "states": [„“ sure / „?“ proposed / „!“ open], "who": [(account, analytic, name)]}]}. The values of a table of two
years are the year and the year before; of a movement — the start, what was added, what went, the end.
"""
from __future__ import annotations

import difflib
import os
import re
import sys
from collections import defaultdict
from decimal import Decimal

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)
import cashflow as CF  # noqa: E402
import fixed_assets as FA  # noqa: E402
import report as R  # noqa: E402
import rounding  # noqa: E402
import scheti_engine as E  # noqa: E402
import statements as ST  # noqa: E402

ZERO = Decimal(0)
THOUSAND = Decimal(1000)
NOW, BEFORE = 0, 1                                    # the columns of a table of two years
SURE, PROPOSED, OPEN = "", "?", "!"
OWN = "="                                             # a row of a kind the plugin does not know: „=“ and its name
LARGE = Decimal("0.05")                               # of a table: from here a kind the plugin does not know has its own row
STOCKS = ("отсрочени", "запаси", "вземания", "инвестиции", "пари", "капитал", "задължения")       # the tables of two dates
OF_YEAR = ("приходи", "материали", "услуги", "персонал", "разходи", "финансови-разходи", "финансови-приходи", "резултат")  # … of two years
MOVING = ("провизии", "финансирания")                 # … of a movement
ASSETS, FINANCIAL = "активи", "финансови-активи"      # the kinds of fixed assets, in three tables, and the financial ones
BY_KIND = ("материали", "услуги")                     # the tables where it may
BIG = Decimal("0.1")                                  # of a table: from here somebody is told of an account among „други“
OTHERS = ("вземания", "задължения")                   # … in these
DEALS = "сделки"                                      # the settlements with the related parties
PARTNERS = ("15", "22", "26", "40", "41", "42", "43", "44", "48", "49", "52")        # the accounts with partners on them
DEBIT = ("22", "26", "402", "41", "426", "44", "52")  # those that hold what we are owed
CREDIT = ("15", "40", "412", "425", "497")            # … and what we owe; else its balance tells
ALONE = ("221", "222", "223", "26", "493", "496", "498", "499")      # of them, those that may have no analytics and still be with a related party
BY_NATURE = {"221": "дъщерно предприятие", "222": "асоциирано предприятие", "425": "собственик на капитала", "426": "собственик на капитала",
             "493": "собственик на капитала"}         # what a partner on such an account is to the firm
GENERIC = re.compile(r"^(друг|разни|разн\.|проч|общ|неразпредел|разходи за външни услуги|външни услуги|услуги$|разходи за материали|"
                     r"материали$|суровини и материали|без )", re.I)
LEGAL = {"оод", "еоод", "ад", "еад", "ет", "сд", "кд", "кда", "дззд", "ood", "eood", "ad", "ead", "ltd", "pty", "plc", "gmbh", "ag", "kg", "llc",
         "inc", "corp", "srl", "spa", "sarl", "sas", "bv", "nv", "doo"}
LINKS = {"на", "от", "за", "към", "с", "със", "по", "при", "и", "в", "във", "до", "без"}        # words that end no name
FOREIGN = re.compile(r"\b(USD|GBP|CHF|EUR|RON|TRY|RSD|CZK|PLN|HUF|SEK|NOK|DKK|JPY|CNY|CAD|AUD|МКД|MKD|AED|BGN)\b")
CURRENCY_WORDS = (("EUR", "евро"), ("BGN", "лева|лв"), ("USD", "долар"), ("GBP", "паунд"), ("CHF", "франк"))


def load(folder=None):
    out = defaultdict(list)
    for r in ST.read_csv(os.path.join(folder or ST._data_dir(), "notes-rows.csv")):
        out[r["table"]].append(r)
    return out


def tokens(row):
    """[(sign, a line, that line alone — without its parts)] of a row's lines: „А-Б -А-Б-IV“, „Р-2=“."""
    return [(-1 if t[0] == "-" else 1, t.strip("-="), t[-1] == "=") for t in row["lines"].split()]


def found(words, analytic, name):
    """Where a name has one of the words, at the start of a word of it: (2 — in the analytic, 1 — in the account's name; how
    early; how long the word is). None when nowhere."""
    for level, text in ((2, analytic), (1, name)):
        at = [(level, -m.start(), len(w)) for w in words.split("|")
              if (m := re.search(rf"(?<!\w){re.escape(w)}", text or "", re.I))]
        if at:
            return max(at)
    return None


def titled(name, most=40):
    """The name of a kind as a row of a table: „РАЗХОДИ ЗА ТАКСИ“ → „Такси“. A long one ends with a whole word."""
    name = " ".join(re.sub(r"^[\d\s./-]+", "", str(name or "")).split())
    name = re.sub(r"^разходи? (за|от|по) ", "", name, flags=re.I)
    if name.isupper():
        name = name.lower()
    if len(name) > most:
        words = name[:most + 1].split(" ")[:-1] or [name[:most]]
        while len(words) > 1 and (words[-1].casefold() in LINKS or not re.search(r"\w", words[-1])):
            words.pop()
        name = " ".join(words)
    return (name[:1].upper() + name[1:]).strip(" ,;:–-")


def words_of(name):
    return re.findall(r"[^\W_]+", str(name or "").casefold())


def partner_key(name):
    """A partner's name to compare: without the legal form, the quotes, the case."""
    return " ".join(w for w in words_of(name) if w not in LEGAL)


def alike(a, b):
    """Are two partners' names nearly the same."""
    return difflib.SequenceMatcher(None, partner_key(a), partner_key(b)).ratio() >= 0.8


def same_party(name, analytic):
    """Is an analytic of this partner: by its name; by the name with its legal form and something more („Алфа ООД - данъци“, „глоба
    на Алфа ООД“) — not „Алфа Трейд ООД“ for „Алфа“; or by a person's name without the middle one."""
    a, b = partner_key(name).split(), partner_key(analytic).split()
    if not a or a == b:
        return bool(a)
    text = " ".join(str(analytic or "").casefold().replace("_", " ").split())
    m = re.search(r"(?<!\w)" + r"\W+".join(map(re.escape, a)) + r"(?!\w)", text)
    if m:
        head, tail = words_of(text[:m.start()]), text[m.end():]
        legal = (words_of(tail) or [""])[0] in LEGAL
        begins = not head or head[-1] in LINKS or re.search(r"[-–—,;:(/]\s*\W?$", text[:m.start()])
        return bool(begins and (legal or len(a) > 1 and (not words_of(tail) or re.match(r"\W?\s*[-–—,;:(/]", tail))))
    person = not LEGAL & (set(words_of(name)) | set(words_of(analytic)))
    return bool(person and min(len(a), len(b)) > 1 and a[0] == b[0] and a[-1] == b[-1] and (set(a) < set(b) or set(b) < set(a)))


def currencies(text):
    """The currencies a name speaks of."""
    return set(FOREIGN.findall(str(text).upper())) | {code for code, words in CURRENCY_WORDS if re.search(rf"(?<!\w)({words})", str(text), re.I)}


class Breakdown:
    """The tables of a model. rules: [{"table", "account", "analytic", "row"}] — the client's; typed: {table: {row: {"1" / "2":
    thousands}}} — of this year's приложение; last: {table: {row: Decimal thousands}} — of the year before, in this year's
    currency. said: what somebody should know [(table, text, the same without the amounts somebody typed — for the client's
    history)]; before: the tables whose year before waits for somebody {table: (its thousands in the ГФО or None, the rows that
    share them)}."""

    def __init__(self, model, rules=(), typed=None, last=None, data_folder=None):
        self.model, self.typed, self.last = model, typed or {}, last or {}
        self.rows, self.rules = load(data_folder), list(rules or [])
        self.sheet = model["data"]["sheet"]
        self.statement = {c: r for c, r in model["data"]["statement"].items() if r["form"] == "nature"}
        self.deals = ST.read_csv(os.path.join(data_folder or ST._data_dir(), "notes-deals.csv"))
        self.chains, self.said, self.before, self.tables = {}, [], {}, {}
        self._refuse_wrong()
        b = model["balance"]
        self.two = bool(b["prior_thousands"]["totals"]["А"] or b["prior_thousands"]["totals"]["П"] or model["opr"]["prior_thousands"])
        self.atoms = self._balance_atoms()
        self.atoms.update(self._income_atoms())
        for table in STOCKS + OF_YEAR:
            self._keep(self._two_years(table))
        self._keep(self._assets())
        for table in MOVING:
            self._keep(self._movement(table))
        self._covered()

    def _keep(self, tables):
        for t in [tables] if isinstance(tables, dict) else tables or []:
            if t["rows"]:
                self.tables[t["id"]] = t

    def _say(self, table, text, short=""):
        self.said.append((table, text, short or text))

    def _refuse_wrong(self):
        for r in self.rules:
            if r["table"] == DEALS:                             # whose an account is: the row is a party's name
                continue
            ids = {x["row"] for x in self.rows.get(r["table"], []) if x["kind"] not in ("=", "incl")}
            if not ids or r["row"] not in ids and not (r["row"].startswith(OWN) and r["row"][1:].strip() and r["table"] in BY_KIND):
                raise E.InputError(f"annual.json: правило за {r['account']} — „{r['row']}“ не е ред от таблица „{r['table']}“ "
                                   f"({', '.join(sorted(ids)) or 'няма такава'})")
        for table, rows in self.typed.items():
            ids = {x["row"]: x["kind"] for x in self.rows.get(table, []) if x["kind"] != "="}
            for row in rows:
                name, _, part = row.partition(":")
                if not (ids.get(name) == "due" and part == "над" or name in ids and not part or row.startswith(OWN) and table in BY_KIND):
                    raise E.InputError(f"annual.json: „{row}“ не е ред от таблица „{table}“ ({', '.join(ids) or 'няма такава'})")

    # -- the thousands of the ГФО ------------------------------------------------------
    def of(self, line):
        return self.sheet if line in self.sheet else self.statement

    def chain(self, line):
        """{the line and those it is a part of: how deep it is}."""
        if line not in self.chains:
            rows, out, c = self.of(line), [], line
            while c:
                out.append(c)
                c = rows[c]["parent"]
            self.chains[line] = {c: len(out) - i for i, c in enumerate(out)}
        return self.chains[line]

    def k(self, line, col=NOW):
        """A line's thousands; None where the ГФО has no ОПР of the year before."""
        if line in self.sheet:
            t = self.model["balance"]["prior_thousands" if col else "thousands"]
            return int(t["lines"].get(line, 0))
        t = self.model["opr"]["prior_thousands" if col else "thousands"]
        if t is None:
            return None if self.two else 0
        return int(t["lines"][line]) if line in t["lines"] else int(t["values"].get(line, 0))

    def own_k(self, line, col=NOW):
        """What a line has beside its parts."""
        whole = self.k(line, col)
        return None if whole is None else whole - sum(
            self.k(c, col) for c, r in self.of(line).items() if r["parent"] == line and r["kind"] not in rounding.NATURE_SKIP)

    def due(self, line, col=NOW):
        """The thousands of a line that are due after one year."""
        t = self.model["balance"]["prior_thousands" if col else "thousands"]["due"]
        if (line, "над") in t and rounding.is_split(self.sheet, line):
            return int(t[(line, "над")])
        return sum(int(v) for (c, d), v in t.items() if d == "над" and line in self.chain(c))

    # -- the accounts behind the lines -------------------------------------------------
    def _name(self, account):
        return (self.model["accounts"].get(account) or {}).get("name", "") or (
            "в началните салда на ведомостта" if account == "разлика" else "")

    def _balance_atoms(self):
        """{line: [{"line", "account", "analytic", "given", "name", "exact": [now, the year before]}]} of the баланс."""
        out = {}
        for col, which in enumerate(("current", "prior")):
            for line, trace in self.model["balance"][which]["trace"].items():
                for t in trace:
                    given = t["rule"] == "разпределение"
                    a = out.setdefault((line, t["account"], t["analytic"], given), {
                        "line": line, "account": t["account"], "analytic": t["analytic"], "given": given,
                        "name": self._name(t["account"]), "exact": [ZERO, ZERO]})
                    a["exact"][col] += t["amount"]
        by_line = defaultdict(list)
        for key in sorted(out):
            a = dict(out[key], line=self._whole(out[key]["line"]))
            by_line[a["line"]] += self._opened(a) if self._asks_names(a["line"]) else [a]
        return by_line

    def _whole(self, line):
        """The line a „в т.ч.“ is a part of; another line itself."""
        return self.of(line)[line]["parent"] if self.of(line)[line]["kind"] == "incl" else line

    def _asks_names(self, line):
        """Does a row of the line go by the words of a name — or by an analytic, in a rule of the client."""
        return any(r["words"] and any(c in self.chain(line) for _, c, _ in tokens(r)) for rows in self.rows.values() for r in rows) or any(
            r.get("analytic") for r in self.rules)

    def _opened(self, atom):
        """An account the баланс takes whole, by its analytics — when they give its amount at both dates."""
        analytics = (self.model["accounts"].get(atom["account"]) or {}).get("analytics") or []
        if atom["analytic"] or atom["given"] or not analytics:
            return [atom]
        sign, out = 1 if atom["line"].startswith("А") else -1, {}
        for x in analytics:
            a = out.setdefault(x["name"], dict(atom, analytic=x["name"], exact=[ZERO, ZERO]))
            a["exact"][NOW] += sign * x["closing"]
            a["exact"][BEFORE] += sign * x["opening"]
        if any(sum((a["exact"][col] for a in out.values()), ZERO) != atom["exact"][col] for col in (NOW, BEFORE)):
            return [atom]
        return [a for a in out.values() if any(a["exact"])]

    def _income_atoms(self):
        """The same of the ОПР, for the year. An account's amount on a line is opened by the analytics its entries have it
        on, while together they give that amount."""
        opr = self.model["opr"]["current"]
        if not opr:
            return {}
        whole, by = defaultdict(lambda: ZERO), defaultdict(dict)
        for trace in opr["trace"].values():
            for t in trace:
                line, sign = self._side(t["rule"]["target"])
                whole[(self._whole(line), t["counter"] if t["account"].startswith("123") else t["account"])] += sign * t["amount"]
        for (line, account, analytic), x in self._by_analytic().items():
            parts = by[(self._whole(line), account)]
            parts[analytic] = parts.get(analytic, ZERO) + x
        out = defaultdict(list)
        for (line, account), x in sorted(whole.items()):
            parts = by.get((line, account)) or {}
            if sum(parts.values(), ZERO) != x:
                parts = {"": x}
            out[line] += [{"line": line, "account": account, "analytic": analytic, "given": False, "name": self._name(account),
                           "exact": [v]} for analytic, v in sorted(parts.items()) if v]
        return out

    def _side(self, target):
        """(the line, the sign its amounts have on it) of a rule of the ОПР: the change of the stocks of production is a rise or a
        fall, on either side of the ОПР, and its amounts are kept as a rise."""
        if target != ST.CHANGE:
            return target, 1
        fall = any(t["rule"]["target"] == target for t in self.model["opr"]["current"]["trace"].get("Р-1", []))
        return ("Р-1", -1) if fall else ("П-2", 1)

    def _by_analytic(self):
        """{(line, account, analytic): amount} straight from the entries, by the same rules as the ОПР's."""
        names, cache, out = self.model["names"], {}, defaultdict(lambda: ZERO)
        rules = list(self.model["client"]["income_rules"]) + self.model["data"]["income_rules"]

        def rule_of(account, counter):
            if (account, counter) not in cache:
                cache[(account, counter)] = ST.income_rule(rules, account, counter, names)
            return cache[(account, counter)]

        def take(account, analytic, counter, side, amount):
            r = rule_of(account, counter)
            if r and r["target"] != "—":
                line, sign = self._side(r["target"])
                key = (counter, "") if account.startswith("123") else (account, analytic)
                out[(line, *key)] += sign * (amount if r["direction"] == side else -amount)
        for _, e in self.model["entries"]:
            pairs, rest = CF.entry_pairs(e)
            for dr, of_dr, kr, of_kr, amount in pairs:
                take(dr, of_dr, kr, "Дт", amount)
                take(kr, of_kr, dr, "Кт", amount)
            for l in rest:
                others = sorted({x["account"] for x in rest if x["side"] != l["side"]})
                if len({(r["target"], r["direction"]) if r else None for r in (rule_of(l["account"], c) for c in others)}) == 1:
                    take(l["account"], l["sub_name"] or "", others[0], "Дт" if l["side"] == "D" else "Кт", l["amount"])
        return out

    # -- which row an account goes to --------------------------------------------------
    def candidates(self, table, line):
        """The rows of a table a line may go to: those that name it, or the nearest line it is a part of."""
        chain, out = self.chain(line), []
        for r in self.rows[table]:
            if r["kind"] in ("=", "incl"):
                continue
            depth = max((chain[c] for _, c, alone in tokens(r) if c in chain and not (alone and c != line)), default=0)
            out += [(depth, r)] if depth else []
        deepest = max((d for d, _ in out), default=0)
        return [r for d, r in out if d == deepest]

    def place(self, table, atom):
        """(the row, how it is told: „own“, „words“, „account“ or „line“) of an account."""
        own = self.ruled(table, atom["account"], atom["analytic"])
        if own:
            return own, "own"
        best, key = None, None
        for r in self.candidates(table, atom["line"]):
            account = max((len(p) for p in r["accounts"].split() if atom["account"].startswith(p)), default=None) if r["accounts"] else 0
            said = found(r["words"], atom["analytic"], atom["name"]) if r["words"] else (0, 0, 0)
            if account is None or said is None:
                continue
            k = (said, account)
            if key is None or k > key:
                best, key = r, k
        if best is None:
            raise E.InputError(f"таблица „{table}“: {atom['account']} на ред {atom['line']} няма свой ред")
        return best["row"], "words" if best["words"] else "account" if best["accounts"] else "line"

    def ruled(self, table, account, analytic):
        """The row the client's own rules put an account on; one for the analytic before one for the whole account."""
        for r in sorted(self.rules, key=lambda r: (bool(r.get("analytic")), len(r["account"])), reverse=True):
            if r["table"] == table and account.startswith(r["account"]) and (not r.get("analytic") or CF.same_partner(r["analytic"], analytic)):
                return r["row"]
        return ""

    def default(self, table, line):
        """The row of an amount without an account behind it: the usual one, else the one for whatever has none."""
        rows = self.candidates(table, line)
        return next((r["row"] for r in rows if r["kind"] == "usual"), next(
            (r["row"] for r in rows if not r["accounts"] and not r["words"]), rows[0]["row"]))

    def _lines(self, table):
        """[(line, sign)] a table takes from: those its rows name, with their parts."""
        named = [t for r in self.rows[table] if r["kind"] not in ("=", "incl") for t in tokens(r)]
        out = []
        for line, r in (*self.sheet.items(), *self.statement.items()):
            if r["kind"] in ("incl", "side", "section", "total") and not any(c == line for _, c, _ in named):
                continue
            chain = self.chain(line)
            near = max(((chain[c], sign) for sign, c, alone in named if c in chain and not (alone and c != line)), default=None)
            if near and r["kind"] != "incl":
                out.append((line, near[1]))
        return out

    # -- the tables of two years -------------------------------------------------------
    def _two_years(self, table):
        columns = (NOW, BEFORE) if self.two else (NOW,)
        values, states, who = defaultdict(lambda: [0, 0]), defaultdict(lambda: [SURE, SURE]), defaultdict(list)
        split, takes = {}, set()                                # the ОПР's lines with several rows here, and those rows
        renamed = self._unknown_kinds(table)
        for line, sign in self._lines(table):
            exact = defaultdict(lambda: [ZERO, ZERO])
            for a in self.atoms.get(line, []):
                row = renamed.get((a["account"], a["analytic"])) or self.place(table, a)[0]
                for col, x in enumerate(a["exact"]):
                    exact[row][col] += x
                who[row].append((a["account"], a["analytic"], a["name"]))
            several = line in self.statement and len({r["row"] for r in self.candidates(table, line)} | set(exact)) > 1
            for col in columns:
                whole = self.own_k(line, col)
                if col == BEFORE and line in self.statement:
                    if whole is None:                           # no ОПР of the year before in the ГФО
                        for row in exact or ([self.default(table, line)] if self.own_k(line) else []):
                            values[row][col], states[row][col] = None, OPEN
                            self.before[table] = (None, [])
                    elif several:
                        split[line] = sign * whole
                        takes |= set(exact)
                    elif whole:
                        values[self.default(table, line)][col] += sign * whole
                    continue
                items = [(row, x[col] / THOUSAND) for row, x in exact.items()]
                if whole and not any(x for _, x in items):
                    items = [(self.default(table, line), Decimal(whole))]
                for row, v in rounding.largest_remainder(items, whole).items():
                    values[row][col] += sign * v
        if split:
            self._year_before(table, values, states, split, takes)
        if table in OTHERS:
            self._big_others(table, values)
        order = list(dict.fromkeys(r["row"] for r in self.rows[table] if r["kind"] not in ("=", "incl")))
        rest = next((r["row"] for r in self.rows[table] if r["kind"] == "rest"), None)
        extra = sorted((r for r in values if r.startswith(OWN)), key=lambda r: -abs(values[r][NOW]))
        order = [r for r in order if r != rest] + extra + ([rest] if rest else [])
        text = {r["row"]: r["text"] for r in self.rows[table]}
        rows = [{"id": r, "kind": "", "text": text.get(r) or r[len(OWN):], "values": values[r][:len(columns)],
                 "states": states[r][:len(columns)], "who": who.get(r) or [],
                 "new": r.startswith(OWN) and not any(x["row"] == r and x["table"] == table for x in self.rules)}
                for r in order if r in values and any(v or v is None for v in values[r][:len(columns)])]
        return self._ended(table, self._by_due(table, rows, columns), columns)

    def _big_others(self, table, values):
        """An account whose name says nothing, with much of the table on it: somebody has to know what it is."""
        whole, by, row = sum(abs(v[NOW]) for v in values.values()), defaultdict(lambda: ZERO), "други"
        for line, _ in self._lines(table):
            for a in self.atoms.get(line, []):
                if self.place(table, a) == (row, "line"):
                    by[(a["account"], a["analytic"] or a["name"])] += a["exact"][NOW] / THOUSAND
        for (account, name), x in sorted(by.items(), key=lambda kv: -abs(kv[1])):
            if whole and abs(x) >= BIG * whole:
                text = next(r["text"] for r in self.rows[table] if r["row"] == row)
                self._say(table, f"в „{text}“ е {account} {name} — {rounding.half_up(x)} хил.: какво е? Ако е заем или друго, за което има ред, "
                                 "отива там", f"в „{text}“ има голяма сума на една партида")

    def _unknown_kinds(self, table):
        """{(account, analytic): „=its name“} of the costs whose kind the plugin does not know, where they are a large part of
        the table."""
        if table not in BY_KIND:
            return {}
        rest = next(r["row"] for r in self.rows[table] if r["kind"] == "rest")
        atoms = [(a, *self.place(table, a)) for line, _ in self._lines(table) for a in self.atoms.get(line, [])]
        whole, named = sum((abs(a["exact"][NOW]) for a, _, _ in atoms), ZERO), defaultdict(list)
        for a, row, how in atoms:
            name = titled(a["analytic"] or a["name"])
            if row == rest and how != "own" and name and not GENERIC.match(name):
                named[name].append(a)
        return {(a["account"], a["analytic"]): OWN + name for name, group in named.items()
                if whole and abs(sum(a["exact"][NOW] for a in group)) >= LARGE * whole for a in group}

    def _year_before(self, table, values, states, split, takes):
        """The year before of the rows that share a line of the ОПР: typed for this приложение, or last year's, or proposed when
        there is one row this year, or open."""
        may = {r["row"] for line in split for r in self.candidates(table, line)}
        takes = takes or {self.default(table, next(iter(split)))}
        whole, sure = sum(split.values()), {row: v[BEFORE] for row, v in values.items() if v[BEFORE]}
        typed = {row: Decimal(v["2"]) for row, v in (self.typed.get(table) or {}).items() if "2" in v}
        year = self.model["prior_end"].year

        def put(parts, state=SURE):
            for row, v in parts.items():
                values[row][BEFORE], states[row][BEFORE] = sure.get(row, 0) + v, state

        def parts_of(given):
            return {row: v - sure.get(row, 0) for row, v in given.items() if row in may or row.startswith(OWN)}
        if typed:
            parts, missing = parts_of(typed), [row for row in takes if row not in typed]
            if sum(parts.values()) == -whole:                   # a tax typed without its sign
                parts = {row: -v for row, v in parts.items()}
            if any(v % 1 for v in parts.values()):              # exact amounts: together they are rounded to the line's thousands
                if not missing and abs(sum(parts.values()) - whole) <= max(2, len(parts)):
                    put(rounding.largest_remainder(list(parts.items()), whole))
                    return
                parts = {row: rounding.half_up(v) for row, v in parts.items()}
            parts = {row: int(v) for row, v in parts.items()}
            left = whole - sum(parts.values())
            if left and len(missing) == 1:
                parts[missing[0]], missing, left = left, [], 0
            put(parts, PROPOSED if left else SURE)
            if left:
                for row in missing:
                    values[row][BEFORE], states[row][BEFORE] = None, OPEN
                self._say(table, f"въведеното за {year} г. дава {sum(parts.values())} хил., а в ГФО е {whole} хил.: "
                                 f"{'липсват' if left > 0 else 'в повече са'} {abs(left)} хил.", f"въведеното за {year} г. не дава реда в ГФО")
                self.before[table] = (whole, sorted(takes))
            return
        if not whole:
            return
        last = {row: v for row, v in parts_of(self.last.get(table) or {}).items() if v}
        if last and abs(sum(last.values()) - whole) <= max(2, len(last)):
            put(rounding.largest_remainder(list(last.items()), whole))
            return
        if last:
            self._say(table, f"миналата година по видове дава {rounding.half_up(sum(last.values()))} хил. за {year} г., а в ГФО е "
                             f"{whole} хил.: не е взето")
        one = next(iter(takes)) if len(takes) == 1 else None
        if one and any(r["alone"] and r["row"] == one for r in self.rows[table]):
            put({one: whole})                                   # not opened by kinds: the row is the line
            return
        if one:
            put({one: whole}, PROPOSED)
        else:
            for row in takes:
                values[row][BEFORE], states[row][BEFORE] = None, OPEN
        self.before[table] = (whole, sorted(takes))

    def _by_due(self, table, rows, columns):
        """The rows of the bank loans and of the leasing in two each: what is due after one year, and within it."""
        kinds = {r["row"]: r for r in self.rows[table] if r["kind"] == "due"}
        mine = [r for r in rows if r["id"] in kinds]
        if not mine:
            return rows
        line = tokens(kinds[mine[0]["id"]])[0][1]
        later = {r["id"]: [0, 0] for r in mine}
        first = mine[0]["id"]
        asked = mine[1]["id"] if len(mine) > 1 else None
        state = [SURE, SURE]
        for col in columns:
            whole = {r["id"]: r["values"][col] for r in mine}
            total = min(self.due(line, col), sum(whole.values()))
            typed = ((self.typed.get(table) or {}).get(f"{asked}:над") or {}).get(str(col + 1)) if asked else None
            typed = None if typed is None else rounding.half_up(typed)
            least, most = (max(0, total - whole[first]), min(total, whole[asked])) if asked else (0, 0)
            if asked and typed is not None and least <= typed <= most:
                later[asked][col] = typed
            elif asked:                                         # the bank loans are the long ones, until somebody says otherwise
                later[asked][col], state[col] = least, PROPOSED if least < most else SURE
                if typed is not None:
                    self._say(table, f"„{kinds[asked]['text']}“ над 1 година: {typed} хил. не може да е — общо над 1 година "
                                     f"са {total}, а целият ред е {whole[asked]} хил.", f"въведеното за „{kinds[asked]['text']}“ над 1 година не може да е")
            later[first][col] = total - (later[asked][col] if asked else 0)
        out = []
        for r in rows:
            if r["id"] not in kinds:
                out.append(r)
                continue
            part = later[r["id"]][:len(columns)]
            if not any(part) and not (r["id"] == asked and PROPOSED in state[:len(columns)]):
                out.append(r)
                continue
            for name, vs, st in (("над", part, state if r["id"] == asked else [SURE, SURE]),
                                 ("до", [v - p for v, p in zip(r["values"], part)], [SURE, SURE])):
                if any(vs) or PROPOSED in st[:len(columns)]:
                    out.append({**r, "id": f"{r['id']}:{name}", "values": vs, "states": st[:len(columns)],
                                "text": f"{r['text']} — {'дългосрочна' if name == 'над' else 'краткосрочна'} част"})
        return out

    def _ended(self, table, rows, columns):
        """The table with its „в т.ч.“ rows and its sum — which has to be the ГФО's."""
        text = {r["row"]: r for r in self.rows[table]}
        if len(rows) == 1 and text.get(rows[0]["id"], {}).get("alone"):
            rows[0]["text"] = text[rows[0]["id"]]["alone"]
        for r in rows:
            r["text"] = profit_or_loss(r["text"], r["values"])
        parts, below = [], {"осигуровки": "пенсии"}             # the row a „в т.ч.“ is under; else it is under the sum
        for r in self.rows[table]:
            if r["kind"] == "incl":
                vs = [self._part(r["lines"], col, (self.typed.get(table) or {}).get(r["row"]) or {}) for col in columns]
                if any(vs):
                    parts.append({"id": r["row"], "kind": "-", "text": r["text"], "values": vs, "states": [OPEN if v is None else SURE for v in vs],
                                  "who": []})
        out = []
        for r in rows:
            out.append(r)
            out += [p for p in parts if below.get(r["id"]) == p["id"]]
        out += [p for p in parts if p not in out]
        total = next((r for r in self.rows[table] if r["kind"] == "="), None)
        if total and rows:
            vs = [self._sum(total, col) for col in columns]
            for col in columns:
                got = [r["values"][col] for r in rows]
                if None not in got and vs[col] is not None and sum(got) != vs[col] and not any(r["states"][col] for r in rows):
                    raise E.InputError(f"таблица „{table}“: редовете дават {sum(got)} хил., а в ГФО е {vs[col]} хил.")
            if len(rows) > 1:
                last = {"id": "=", "kind": "=", "text": profit_or_loss(total["text"], vs), "values": vs,
                        "states": [OPEN if v is None else SURE for v in vs], "who": []}
                incl = [p for p in out if p["kind"] == "-" and p["id"] not in below.values()]
                out = [r for r in out if r not in incl] + [last] + incl
        return {"id": table, "rows": out}

    def _sum(self, row, col):
        """The sum row's thousands, from the ГФО."""
        if row["lines"] == "result":
            t = self.model["opr"]["prior_thousands" if col else "thousands"]
            return int(t["values"]["result"]) if t else None if self.two else 0
        got = [self.k(c, col) for _, c, _ in tokens(row)]
        return None if None in got else sum(sign * v for (sign, _, _), v in zip(tokens(row), got))

    def _part(self, what, col, typed):
        """A „в т.ч.“ row's thousands. One that is empty in the ГФО for the year before, though the row above it and this year are
        not, is unknown there and not nothing: None, until somebody says it."""
        if what == "валута":
            return rounding.thousands(self._foreign(col))
        line, _, over = what.partition(":")
        if over:
            return self.due(line, col)
        v = self.k(line, col)
        if col == BEFORE and v == 0 and self.k(line) and self.k(self.of(line)[line]["parent"], BEFORE):
            return rounding.half_up(typed["2"]) if "2" in typed else None
        return v

    def _foreign(self, col):
        """The cash held in another currency than the books'."""
        return sum((a["exact"][col] for line, atoms in self.atoms.items() if line in self.sheet and "А-В-IV" in self.chain(line)
                    for a in atoms if self.foreign(a)), ZERO)

    def foreign(self, atom):
        """The foreign currency of an account of cash, by its names: a set of codes, „валута“ when only its number tells. An account
        that is still called a lev one is in euro since 2026."""
        own = {"EUR", "BGN"} if self.model["currency"] == "EUR" else {"BGN"}
        codes = currencies(f"{atom['name']} {atom['analytic']}")
        return codes - own or ({"валута"} if not codes and atom["account"][:3] in ("502", "504") else set())

    # -- the movements -----------------------------------------------------------------
    def _movement(self, table):
        """What the accounts of a table's lines had at the start, what was added to them and taken from them, and at the end."""
        lines, exact, k = [c for c, _ in self._lines(table)], defaultdict(lambda: [ZERO, ZERO]), defaultdict(lambda: [0, 0])
        who, seen = defaultdict(list), set()
        for line in lines:
            shares = defaultdict(lambda: [ZERO, ZERO])
            for a in self.atoms.get(line, []):
                row = self.place(table, a)[0]
                for col in (NOW, BEFORE):
                    shares[row][col] += a["exact"][col]
                acc = self.model["accounts"].get(a["account"]) or {"debit": ZERO, "credit": ZERO, "analytics": []}
                turned = [x for x in acc["analytics"] if x["name"] == a["analytic"]] if a["analytic"] else [acc]
                plus, minus = sum((x["credit"] for x in turned), ZERO), sum((x["debit"] for x in turned), ZERO)
                change = a["exact"][NOW] - a["exact"][BEFORE]
                if a["given"] or plus - minus != change:        # only a part of the account, or a balance placed by its side
                    plus, minus = max(change, ZERO), max(-change, ZERO)
                exact[row][0] += plus
                exact[row][1] += minus
                who[row].append((a["account"], a["analytic"], a["name"]))
                seen.add(a["account"])
            for col in (NOW, BEFORE):
                whole = self.own_k(line, col)
                items = [(row, x[col] / THOUSAND) for row, x in shares.items()]
                if whole and not any(x for _, x in items):
                    items = [(self.default(table, line), Decimal(whole))]
                for row, v in rounding.largest_remainder(items, whole).items():
                    k[row][col] += v
        for account, acc in self.model["accounts"].items():     # one that began and ended with nothing
            if account in seen or not acc["credit"] or acc["opening"] or acc["closing"]:
                continue
            r = ST.balance_rule(self.model["data"]["balance_rules"], account, "Кт", "", self.model["client"]["balance_rules"], acc["name"])
            if r and r["target"] in lines and acc["credit"] == acc["debit"]:
                row = self.place(table, {"line": r["target"], "account": account, "analytic": "", "name": acc["name"]})[0]
                exact[row][0] += acc["credit"]
                exact[row][1] += acc["debit"]
                k[row][NOW] += 0
                who[row].append((account, "", acc["name"]))
        rows = []
        for r in dict.fromkeys(r["row"] for r in self.rows[table] if r["kind"] != "="):
            if r not in k:
                continue
            start, end = k[r][BEFORE], k[r][NOW]
            moved, _ = rounding.movements([("+", exact[r][0] / THOUSAND), ("-", -exact[r][1] / THOUSAND)], end - start, "+", "-")
            vs = [start, moved["+"], -moved["-"], end]
            if any(vs):
                rows.append({"id": r, "kind": "", "text": next(x["text"] for x in self.rows[table] if x["row"] == r), "values": vs,
                             "states": [SURE] * 4, "who": who[r]})
        total = next(r for r in self.rows[table] if r["kind"] == "=")
        for col, i in ((BEFORE, 0), (NOW, 3)):
            if sum(r["values"][i] for r in rows) != self._sum(total, col):
                raise E.InputError(f"таблица „{table}“: редовете дават {sum(r['values'][i] for r in rows)} хил., а в ГФО е "
                                   f"{self._sum(total, col)} хил.")
        return {"id": table, "rows": added(rows, total["text"])}

    # -- the fixed assets --------------------------------------------------------------
    def _assets(self):
        """The cost, the depreciation and the balance-sheet value of the kinds of fixed assets — the columns are the справка за
        ДА's, the balance-sheet values the баланс's — and the movement of the financial ones."""
        self.assets = calc = FA.compute(self.model)
        lines = [c for c in calc["lines"] if c.startswith(("А-Б-I-", "А-Б-II-"))]
        items = [it for it in calc["items"] if it["line"] in lines]
        rows = self._kinds_of_assets(items)
        on, out = calc["on_balance"], []
        exact = defaultdict(lambda: defaultdict(lambda: ZERO))
        carried = {i: defaultdict(lambda: defaultdict(lambda: ZERO)) for i in (0, 1)}
        who = defaultdict(list)
        for it in items:
            row, cost = rows[_key(it)], it["kind"] == FA.VALUE
            for i, when in enumerate(("start", "end")):
                exact[row][("g" if cost else "d") + str(i)] += it[when]
                carried[i][it["line"]][row] += it[when] if cost else -it[when]
            who[row].append((it["account"], it["analytic"], it["name"]))
        moved = defaultdict(lambda: ZERO)
        for m in calc["moves"]:
            if m["line"] in lines and m["column"] in FA.SIGN:
                how = ("analytic", "allocation") if m["id"] == "салдо" else ("account",)
                row = next(rows[key] for key in ((m["line"], m["account"], m["partner"] if h == "analytic" else "", h) for h in how)
                           if key in rows)
                exact[row][m["column"]] += m["amount"]
        for x in calc["inside"]:                                # between two kinds of one line
            to, of = (rows.get((x["line"], x[side], "", "account")) for side in ("debit", "credit"))
            if x["line"] in lines and to != of and None not in (to, of):
                plus, minus = ("2", "3") if x["kind"] == FA.VALUE else ("10", "9")
                for row, col in ((to, plus), (of, minus)):
                    exact[row][col] += x["amount"]
                    moved[col] += x["amount"]
        k = {i: defaultdict(int) for i in (0, 1)}
        for i in (0, 1):
            for line, shares in carried[i].items():
                whole = on[line][i][1]
                parts = [(row, x / THOUSAND) for row, x in shares.items()]
                if whole and not any(x for _, x in parts):
                    parts = [(self.default(ASSETS, line), Decimal(whole))]
                for row, v in rounding.largest_remainder(parts, whole).items():
                    k[i][row] += v

        for line, column, by in calc["rounded"]:                # nothing moved, the баланс rounds the line another way at the end
            if line in lines:
                mine = sorted({r for i in (0, 1) for r in carried[i][line]}, key=lambda r: (abs(k[1][r] - k[0][r]) != by, str(r)))
                exact[mine[0]][column] += by * THOUSAND
                self._say(ASSETS, f"{self.sheet[line]['text']}: движение няма, а балансът закръглява реда по друг начин в двете години — "
                                 f"разликата от {by} хил. е в движенията")
        if calc["charged"]:
            more = calc["charged"][0] - calc["charged"][1]
            self._say(ASSETS, f"начислената амортизация е с {abs(more)} хил. {'повече' if more > 0 else 'по-малко'} от тази в ОПР само от "
                              "закръглението по редове: точните суми са равни")

        def whole(*cols):
            return sum(int(calc["k"][(line, c)]) for line in lines for c in cols) + sum(rounding.thousands(moved[c]) for c in cols)
        place = list(dict.fromkeys(r["row"] for r in self.rows[ASSETS]))
        order = sorted(exact, key=lambda r: place.index(r[0] if isinstance(r, tuple) else r))
        again = ["5", "6"] if whole("5") or whole("6") or any(exact[r][c] for r in order for c in ("5", "6")) else []
        table = [tuple(exact[r][c] / THOUSAND for c in ("g0", "2", "3", *again)) + ((exact[r]["10"] + exact[r]["13"]) / THOUSAND,)
                 for r in order]
        totals = (whole("1"), whole("2"), whole("3"), *(whole(c) for c in again), whole("10", "13"))

        def follows(row, v):
            """The cost at the end; the depreciation at the start, at the end, and charged."""
            up, down = (v[3], v[4]) if again else (0, 0)
            g1 = v[0] + v[1] - v[2] + up - down
            d0, d1 = v[0] - k[0][row], g1 - k[1][row]
            return g1, d0, d1, d1 - d0 + v[-1]

        def cost_of(strict):
            def cost(i, v):
                x, price = exact[order[i]], 0
                for got, true in zip(follows(order[i], v), (x["g1"], x["d0"], x["d1"], x["9"] + x["12"])):
                    if strict and (got and not true or got < 0 <= true):
                        return None
                    price += rounding.error(got, true / THOUSAND)
                return price
            return cost
        found_all = rounding.table(table, totals, cost_of(True)) or rounding.table(table, totals, cost_of(False)) or list(zip(*(
            rounding.largest_remainder([(i, r[j]) for i, r in enumerate(table)], t).values() for j, t in enumerate(totals))))
        text = {r["row"]: r["text"] for r in self.rows[ASSETS]}
        cost, worn, left = [], [], []
        for row, v in zip(order, found_all):
            g1, d0, d1, charged = follows(row, v)
            name = "+".join(row) if isinstance(row, tuple) else row
            about = {"id": name, "kind": "", "text": _joined([text[x] for x in (row if isinstance(row, tuple) else (row,))]), "who": who[row]}
            cost.append({**about, "values": [v[0], v[1], v[2], *([v[3] - v[4]] if again else []), g1]})
            worn.append({**about, "values": [d0, charged, v[-1], d1]})
            left.append({**about, "values": [k[1][row], k[0][row]][:2 if self.two else 1]})
        far = [r for r in self._financial(calc) if any(r["values"])]
        left += [{**r, "values": [r["values"][-1], r["values"][0]][:2 if self.two else 1]} for r in far]
        moving = [r for r in far if r["moved"]]                 # what did not move stands in the balance-sheet values
        for name, rows_of in ((f"{ASSETS}-стойност", cost), (f"{ASSETS}-амортизация", worn), (f"{ASSETS}-балансова", left),
                              (FINANCIAL, far if moving else [])):
            kept = [{**r, "states": [SURE] * len(r["values"])} for r in rows_of if any(r["values"])]
            t = {"id": name, "rows": added(kept, "Общо")}
            out.append({**t, "again": True} if again and name == f"{ASSETS}-стойност" else t)
        total = next(r for r in self.rows[f"{ASSETS}-балансова"] if r["kind"] == "=")
        for col in (NOW, BEFORE)[:2 if self.two else 1]:
            got = sum(r["values"][col] for r in left)
            if got != self._sum(total, col):
                raise E.InputError(f"дълготрайните активи: редовете дават {got} хил., а в ГФО е {self._sum(total, col)} хил.")
        return out

    def _kinds_of_assets(self, items):
        """{an item: its row}. The depreciation goes with the account it is of (2415 with 205); where neither its number nor its
        name says that, the kinds of its line are one row."""
        out, one = {}, {}
        cost = [it for it in items if it["kind"] == FA.VALUE]
        for it in cost:
            out[_key(it)] = self.place(ASSETS, it)[0]
        for it in items:
            if it["kind"] == FA.VALUE:
                continue
            row, how = self.place(ASSETS, it)
            number = it["account"]
            of = ({"241": "20", "242": "21"}.get(number[:3]) or "") + number[3:4]
            if how != "own" and len(of) == 3:
                same = {out[_key(x)] for x in cost if x["account"].startswith(of) and x["line"] == it["line"]}
                row, how = (same.pop(), "account") if len(same) == 1 else (
                    self.place(ASSETS, {"line": it["line"], "account": of, "analytic": it["analytic"], "name": it["name"]})[0], "account")
            elif how in ("line", "account"):
                same = {out[_key(x)] for x in cost if x["line"] == it["line"]}
                if len(same) == 1:
                    row = same.pop()
                elif same:                                      # one row for all of them
                    row = sorted(same)[0]
                    group = set(same)
                    for x in same:
                        group |= one.get(x, set())
                    for x in group:
                        one[x] = group
            out[_key(it)] = row
        order = list(dict.fromkeys(r["row"] for r in self.rows[ASSETS]))
        return {key: tuple(sorted(one[row], key=order.index)) if row in one else row for key, row in out.items()}

    def _financial(self, calc):
        """The rows of the financial assets: the start, what was added, what went, the end."""
        text = {tokens(r)[0][1]: r for r in self.rows[FINANCIAL]}
        out = []
        for line in calc["lines"]:
            if line in text:
                k = {c: int(calc["k"][(line, c)]) for c in ("2", "3", "5", "6", "9", "10", "12", "13")}
                (_, start), (_, end) = calc["on_balance"][line]
                out.append({"id": text[line]["row"], "kind": "", "text": text[line]["text"], "values": [
                    start, k["2"] + k["5"] + k["10"] + k["13"], k["3"] + k["6"] + k["9"] + k["12"], end],
                    "moved": any(calc["eur"][(line, c)] for c in k),
                    "who": [(it["account"], it["analytic"], it["name"]) for it in calc["items"] if it["line"] == line]})
        return out

    # -- nothing is left out -----------------------------------------------------------
    def _covered(self):
        """Every line of the баланс and of the ОПР with an amount has a table."""
        whole = {"А": (f"{ASSETS}-балансова", "отсрочени:актив", "запаси", "вземания", "инвестиции", "пари", "+А-Г", "+А-А"),
                 "П": ("отсрочени:пасив", "капитал", "провизии", "задължения", "финансирания")}
        for side, tables in whole.items():
            for col in (NOW, BEFORE)[:2 if self.two else 1]:
                got = 0
                for name in tables:
                    if name[0] == "+":
                        got += self.k(name[1:], col)
                        continue
                    table, _, only = name.partition(":")
                    t = self.tables.get(table) or {"rows": []}
                    at = {NOW: -1, BEFORE: 0}[col] if table in MOVING else col
                    got += sum(r["values"][at] or 0 for r in t["rows"] if not r["kind"] and (not only or r["id"] == only))
                if got != self.k(side, col):
                    raise E.InputError(f"приложението обяснява {got} хил. от {'актива' if side == 'А' else 'пасива'}, а в баланса са "
                                       f"{self.k(side, col)} хил.: ред без таблица")

    # -- what is asked of one table ----------------------------------------------------
    def value(self, table, row, col=NOW):
        """The thousands of a row, 0 when it is not there."""
        return sum(r["values"][col] or 0 for r in (self.tables.get(table) or {"rows": []})["rows"]
                   if r["id"] == row or r["id"].startswith(row + ":"))

    def names_of(self, table, row):
        return [(account, analytic, name) for r in (self.tables.get(table) or {"rows": []})["rows"]
                if r["id"] == row for account, analytic, name in r["who"]]

    def exact(self, table=None):
        """{table: {row: exact thousands of the year}} of the costs and the revenue: what the next year's приложение takes."""
        out = {}
        for t in (x for x in OF_YEAR if x != "персонал"):       # its rows are lines of the ОПР
            renamed, rows = self._unknown_kinds(t), defaultdict(lambda: ZERO)
            for line, sign in self._lines(t):
                for a in self.atoms.get(line, []):
                    rows[renamed.get((a["account"], a["analytic"])) or self.place(t, a)[0]] += sign * a["exact"][NOW] / THOUSAND
            out[t] = dict(rows)
        return out if table is None else out.get(table, {})

    # -- the settlements with a partner ------------------------------------------------
    def partners(self):
        """[(account, its analytic)] of the ведомост, without the salaries (421); an account without analytics as itself."""
        out = []
        for code, acc in self.model["accounts"].items():
            if code.startswith(PARTNERS) and not code.startswith("421"):
                moved = [x for x in acc["analytics"] if partner_key(x["name"])] or [{**acc, "name": ""}]
                out += [(code, x) for x in moved if any(x[c] for c in ("opening", "debit", "credit", "closing"))]
        return out

    def link(self, account):
        """What a partner on this account is to the firm, by the account itself; „“ when it does not say."""
        return BY_NATURE.get(account[:3]) or ("[връзка]" if re.search(r"свърз", self._name(account), re.I) else "")

    def parties(self, names):
        """({name: [(account, analytic)]}, [what is nobody's, but may be]) of the related parties: what the client's rules say is
        theirs, then what has their name. „–“ in a rule: nobody's. It may be one's when the account is a related party's by what it
        is, when its name is nearly the same, or when it has no names."""
        every, taken, mine = self.partners(), set(), {name: [] for name in names}
        for i, (account, x) in enumerate(every):
            whose = self.ruled(DEALS, account, x["name"])
            if whose:
                taken.add(i)
                name = next((n for n in names if same_party(n, whose) or same_party(whose, n)), None)
                if name:
                    mine[name].append((account, x))
        for same in (lambda a, b: partner_key(a) == partner_key(b), same_party):
            for name in names:
                for i, (account, x) in enumerate(every):
                    if i not in taken and x["name"] and same(name, x["name"]):
                        taken.add(i)
                        mine[name].append((account, x))
        may = [(account, x) for i, (account, x) in enumerate(every) if i not in taken and names and (
            self.link(account) or x["name"] and any(alike(n, x["name"]) for n in names) or not x["name"] and account.startswith(ALONE))]
        return mine, may

    def _for_what(self):
        """{(account, analytic): {what the entries say it was for: amount}} of the settlements with partners."""
        if not hasattr(self, "_deals"):
            self._deals = defaultdict(lambda: defaultdict(lambda: ZERO))
            for _, e in self.model["entries"]:
                for dr, of_dr, kr, of_kr, amount in CF.entry_pairs(e)[0]:
                    for account, analytic, counter, side in ((dr, of_dr, kr, "Дт"), (kr, of_kr, dr, "Кт")):
                        if analytic and account.startswith("41" if side == "Дт" else "40"):
                            text = self._deal(account, counter)
                            if text:
                                self._deals[(account, analytic)][text] += amount
        return self._deals

    def _deal(self, account, counter=""):
        """What a settlement is, by its account; what for, by the counter-account."""
        fits = [r for r in self.deals if account.startswith(r["account"]) and bool(r["counter"]) == bool(counter)
                and counter.startswith(r["counter"])]
        if not fits:
            return ""
        text = max(fits, key=lambda r: (len(r["counter"]), len(r["account"])))["text"]
        if counter.startswith("602"):                           # a service by its kind, when the account says it
            row, how = self.place("услуги", {"line": "Р-2-б", "account": counter, "analytic": "", "name": self._name(counter)})
            if how != "line":
                named = row[len(OWN):] if row.startswith(OWN) else next(r["text"] for r in self.rows["услуги"] if r["row"] == row)
                text = named[:1].lower() + named[1:]
        return text

    def _settled(self, name, found_as):
        """What there was with a partner, exact: [{"name", "text", "exact": [start, arisen, paid, end], "who"}]."""
        by, order = defaultdict(lambda: [ZERO] * 4), {}
        for account, x in found_as:
            side = 1 if account.startswith(DEBIT) and not account.startswith("412") else -1 if account.startswith(CREDIT) else (
                1 if (x["closing"] or x["opening"] or x["debit"] - x["credit"]) >= 0 else -1)
            table = OTHERS[0 if side > 0 else 1]                # a row somebody chose for it there tells what it is
            texts = (self._deal(f"{table}:{self.ruled(table, account, x['name'])}") or self._deal(account) or "разчети").split("|")
            text = texts[0 if side > 0 else -1]
            what = sorted(((v, t) for t, v in self._for_what().get((account, x["name"]), {}).items()), reverse=True)
            if what:
                text += ": " + ", ".join(t for _, t in what[:3]) + (" и други" if len(what) > 3 else "")
            for i, v in enumerate((side * x["opening"], x["debit"] if side > 0 else x["credit"], x["credit"] if side > 0 else x["debit"],
                                   side * x["closing"])):
                by[text][i] += v
            order.setdefault(text, []).append((account, x["name"], self._name(account)))
        return [{"name": name, "text": text, "exact": exact, "who": order[text]} for text, exact in by.items()]

    def _shared(self, cells):
        """{(the index of a settlement, NOW / BEFORE): thousands} where a whole row of the tables is with these partners: together they
        are what the row is — one amount is one number in the whole document."""
        out = {}
        for table, shown in (*((t, t) for t in (*OTHERS, "инвестиции")), (FINANCIAL, f"{ASSETS}-балансова")):
            rows = defaultdict(lambda: [set(), [ZERO, ZERO]])
            for line, _ in self._lines(table):
                for a in self.atoms.get(line, []):
                    row = rows[self.place(table, a)[0]]
                    row[0].add((a["account"], a["analytic"]))
                    row[1] = [x + y for x, y in zip(row[1], a["exact"])]
            for row, (who, exact) in rows.items():
                mine = [i for i, c in enumerate(cells) if all({(account, name), (account, "")} & who for account, name, _ in c["who"])]
                for col, at in ((NOW, 3), (BEFORE, 0))[:2 if self.two else 1]:
                    if exact[col] and sum((cells[i]["exact"][at] for i in mine), ZERO) == exact[col]:
                        parts = [(i, cells[i]["exact"][at] / THOUSAND) for i in mine]
                        out.update({(i, col): v for i, v in rounding.largest_remainder(parts, self.value(shown, row, col)).items()})
        return out

    def settlements(self, found, same=None):
        """What there was with the partners, in thousands: {name: [{"text", "values": [start, arisen, paid, end], "who"}]}. found: what
        parties() has for them; same: {„дивиденти“ / „капитал“: {an exact amount: the thousands it has in the ОСК}} — for what was
        settled in the year."""
        cells, out = [c for name, found_as in found.items() for c in self._settled(name, found_as)], {name: [] for name in found}
        shared = self._shared(cells)
        for i, c in enumerate(cells):
            start, plus, minus, end = c["exact"]
            k0, k1 = shared.get((i, BEFORE), rounding.thousands(start)), shared.get((i, NOW), rounding.thousands(end))
            if not plus and not minus:                          # nothing moved, even if the ГФО rounds the row another way at the two dates
                k0 = k1
            moved = rounding.largest_remainder([("+", plus / THOUSAND), ("-", -minus / THOUSAND)], k1 - k0)
            if same and plus == minus:
                kinds = sorted(same, reverse=any(account.startswith("426") for account, *_ in c["who"]))      # 426: the capital first
                known = next((same[x][plus] for x in kinds if plus in same[x]), None)
                moved = {"+": known, "-": -known} if known is not None else moved
            out[c["name"]].append({"text": c["text"], "values": [k0, moved["+"], -moved["-"], k1], "exact": c["exact"], "who": c["who"]})
        return out


def profit_or_loss(text, values):
    """„Текуща печалба (загуба)“: the one it is in all the years shown."""
    known = [v for v in values if v]
    if known and min(known) > 0:
        return text.replace(" (загуба)", "")
    if known and max(known) < 0:
        text = re.sub(r"печалба \(загуба\)", "загуба", text, flags=re.I)
        return text[:1].upper() + text[1:]
    return text


def added(rows, text):
    """The rows with their sum, when there is more than one."""
    if len(rows) < 2:
        return rows
    return rows + [{"id": "=", "kind": "=", "text": text, "values": [sum(v) for v in zip(*(r["values"] for r in rows))],
                    "states": [SURE] * len(rows[0]["values"]), "who": []}]


def _key(it):
    return it["line"], it["account"], it["analytic"], it["how"]


def _joined(texts):
    """„Транспортни средства, съоръжения, обзавеждане, компютри и други“: several kinds as one row."""
    return ", ".join([texts[0]] + [t[:1].lower() + t[1:] for t in texts[1:]])
