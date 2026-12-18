---
name: razgavaem-otchet
description: Builds „Разгъваем отчет“, a Bulgarian company's баланс and ОПР as one HTML page that opens every line down to the accounts, the partners, the entries and the documents — each account from its opening balance and each month's turnover in the хронология of Счетоводство Плюс to its closing balance, checked against the оборотна ведомост, with a search over the documents and the checks — offline, in any browser. Use it whenever a Bulgarian accountant or a manager wants to see how a figure of the баланс or the ОПР is formed, says things like „как се образува този ред“, „покажи до документ“, „откъде идва тази сума“, „разгъваем отчет“, „сложен отчет“, „отчет за управителя“, or wants a report to explore or to show — even if they never name the program. For the forms to file use otcheti; for the workbook where the accountant confirms which account goes on which line use sapostavyane.
---

# Разгъваем отчет — от реда до документа

You build the report that opens down to the documents: „Разгъваем отчет …
.html“, one file that opens in any browser, offline, with the client's books
inside it. `scripts/report.py` reads the exports, computes everything and
writes the page. **Never write, round or correct a figure by hand.**

**Talk to the user in Bulgarian**, in plain accounting language, briefly.

**Read `references/workflow.md` once per conversation**: what to ask, the
exports, running the script, the questions, the client's file and the rules. It
is common to the plugin's three skills.

## The page „Разгъваем отчет … .html“

| part | what opens |
|---|---|
| Баланс | the form, in thousands or to the cent. A line → the accounts, partners and amounts on it, each with its balance and rule → an account: its opening balance + each month's turnover from the хронология = its closing balance, checked month by month against the ведомост; its analytics; its entries → an entry with all its lines and the other статии of its document |
| ОПР | the form. A line → the accounts and counter-accounts it is made of → the entries → the document; its months as a chart and a table |
| Оборотна ведомост | every account, with a mark whether the хронология rebuilds it |
| Документи | a search by number, partner, account or amount (1234,56) |
| Контроли | the checks, and the page's own: every line is the sum of what it opens to |

The address bar keeps the path: the browser's Back works, and a line's page can
be bookmarked or sent to a colleague who has the same file.

## Workflow

1. **What is wanted, and the exports**: `workflow.md` §1–2. Ask for the
   хронология too: without it the ОПР is not made and the баланс opens only to
   the accounts and partners — not to the entries and documents.
2. **Build**:
   ```
   python "<skill-dir>/scripts/report.py" "<ведомост>.XLS" "<хронология>.XLS" ["<главна книга>.XLS"] --clients "<work>/scheti-clients" --eik <ЕИК> --out "<work>/<папка>" --only explorer
   ```
   The ЕИК is the client's (`workflow.md` §1); a client without its own rules
   yet gets the typical ones. Every run is recorded in the client's history.
3. **Show** (`workflow.md` §3), then how to use the page, in a few lines:
   - open the file with a double click: it opens in the browser and needs no
     internet; nothing leaves the computer;
   - click a line to go one level down: the accounts → an account → its entries
     → the document; the path at the top goes back up, and so does Back;
   - „Документи“ finds a document by number, partner, account or amount.
4. **Questions about a line**: the answer is on the page. Say where it is (for
   example „Баланс → А-В-II-1 → 411 → Клиент А“) and what the page shows there;
   do not retype its figures. A line that looks wrong is answered by a rule or
   an export (`workflow.md` §5, §7), never by a typed number — and recorded
   (`workflow.md` §6): „Записах го като R-0007“.
5. **The answers** to the „?“ questions go into the client's file
   (`workflow.md` §5); build again.
6. **Hand over**, in Bulgarian and briefly:
   - where the file is, and how to open it;
   - **the page holds every entry of the period**: send it only to whom may see
     the books (the firm's manager, the accountant's colleagues) — never
     upload or publish it;
   - what is left for the accountant to confirm;
   - then one line offering the other two: the forms to file (`otcheti`) and
     the workbook where the mapping is checked (`sapostavyane`);
   - and one inviting feedback: „Ако нещо в отчета не е както трябва — кажете
     ми какво и защо; записвам го за разработчика.“

## References

| file | read it for |
|---|---|
| `references/workflow.md` | the common part: exports, the script, the questions, the client's file and history, recording feedback and decisions, the rules |
| `references/outputs.md` | the three outputs (§3 is this page), the client's file |
| `references/balance-sheet.md` | the баланс: the forms, the codes, from the ведомост to the lines |
| `references/income-statement.md` | the ОПР: the lines and their sources, the result |
| `references/account-mapping.md` | how an account reaches a line; the typical rules and the client's |
| `references/controls.md` | the checks К (баланс) and О (ОПР) |

`data/*.csv` are the forms' lines and the typical rules; the script reads them.
