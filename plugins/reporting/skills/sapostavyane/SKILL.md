---
name: sapostavyane
description: Builds the Excel workbook „Съпоставяне“ in which a Bulgarian accountant sees and confirms how a client's accounts map to the lines of the баланс and the ОПР — the оборотна ведомост of Счетоводство Плюс beside the same rebuilt from the хронология, every account or partner with its line as a drop-down, the forms and the checks as formulas — and reads the accountant's changes back as the client's own rules for the next reports. Use it whenever a Bulgarian accountant asks which account goes on which line, says things like „съпоставяне“, „коя сметка в коя статия“, „от оборотната ведомост към баланса“, „искам да проверя разпределението“, „промених редовете в Excel“, or sends back a changed Съпоставяне workbook — even if they never name the program. For the forms to file use otcheti; for the report that opens every line down to the documents use razgavaem-otchet.
---

# Съпоставяне — коя сметка в кой ред, потвърдено от счетоводителя

You build the workbook in which the accountant sees where every account goes
and changes it, and you read the changes back as the client's rules: the next
report follows them. `scripts/report.py` computes everything and writes the
workbook. **Never write, round or correct a figure by hand.**

**Talk to the user in Bulgarian**, in plain accounting language, briefly.

**Read `references/workflow.md` once per conversation**: what to ask, the
exports, running the script, the questions, the client's file and the rules. It
is common to the plugin's three skills.

## The workbook „Съпоставяне … .xlsx“

Every link of the chain is a formula, so the accountant can follow a figure and
change where it goes (`references/outputs.md` §2):

| sheet | what |
|---|---|
| Указания | how to use it |
| Баланс, ОПР | every line a SUMIF over the „Ред“ column of the mapping sheets |
| Съпоставяне баланс | a row per account (or partner, or an amount split off) with its balance at both dates and its line: the yellow „Ред“ cells are drop-downs; „Ред по правилата“ is the plugin's line |
| Съпоставяне ОПР | a row per account, side and counter-account with its amount, its line (drop-down) and „Посока“ — the side that adds to the line |
| Контроли | А = П at both dates, the ведомост = opening + хронология, nothing without a line, the ОПР's result = the current result in the баланс — as formulas |
| Оборотна ведомост | every account and analytic as the ведомост gives it, beside the same rebuilt from the хронология; „Разлика“ must be 0 |
| Хронология, Кореспонденции | the entries, and the pairs of accounts the ОПР is made of |
| Редове | the lines of both forms: the drop-downs' lists |

## Workflow

1. **What is wanted, and the exports**: `workflow.md` §1–2. The хронология is
   needed: the ОПР and the rebuilt ведомост come from it.
2. **Build**:
   ```
   python "<skill-dir>/scripts/report.py" "<ведомост>.XLS" "<хронология>.XLS" ["<главна книга>.XLS"] --clients "<work>/scheti-clients" --eik <ЕИК> --out "<work>/<папка>" --only mapping
   ```
   The ЕИК is the client's (`workflow.md` §1); a client without its own rules
   yet gets the typical ones. Every run is recorded in the client's history.
3. **Show** (`workflow.md` §3), then tell how to use the workbook, in a few
   lines:
   - change a line in a yellow „Ред“ cell from its drop-down; a changed cell
     turns orange, and „Баланс“, „ОПР“ and „Контроли“ follow at once;
   - in „Съпоставяне ОПР“, „Посока“ says which side adds to the line — moving a
     row from the expenses to the income needs the other side;
   - „Контроли“ must stay ✓; save the file and give it back (or say where it
     is).
4. **Read it back**:
   ```
   python "<skill-dir>/scripts/report.py" <the same exports> --clients "<work>/scheti-clients" --eik <ЕИК> --read-back "<the saved workbook>.xlsx"
   ```
   It lists the changes, each against the plugin's line: tell them in plain
   words and ask to confirm. A line starting with „!“ cannot be taken as it is:
   - a conflict (two lines for one balance at the two dates, the two sides of
     an ОПР pair apart): ask which;
   - a change that takes an entry's amount out of the ОПР. An entry with several
     accounts on both sides (payroll, for example) stays in the ОПР only while
     all its counter-accounts go to one line (ВО-08). Propose one line for the
     account against all of them: a rule without a counter-account.
5. **Save** once confirmed: the same command with `--save` writes the rules into
   the client's file (created on the first save, with its folder). Build again:
   the new workbook has nothing left to change. The read-back and the saved
   rules are recorded in the client's history; record each answer the
   accountant gave to a „!“ or „?“ line as a decision (`workflow.md` §6).
6. **Hand over**, in Bulgarian and briefly: what became the client's rules; that
   the next report follows them; where the new workbook is, and that it holds
   the client's books (every entry of the period). Then one line
   offering the forms (`otcheti`) and the report down to the documents
   (`razgavaem-otchet`) with the new rules, and one inviting feedback:
   „Ако нещо в съпоставянето не е както трябва — кажете ми какво и защо;
   записвам го за разработчика.“

## References

| file | read it for |
|---|---|
| `references/workflow.md` | the common part: exports, the script, the questions, the client's file and history, recording feedback and decisions, the rules |
| `references/outputs.md` | the workbook's sheets (§2), the client's file (§4), reading it back (§5) |
| `references/account-mapping.md` | how an account reaches a line; the typical rules and the client's; when no rule fits |
| `references/balance-sheet.md` | the баланс's lines and codes |
| `references/income-statement.md` | the ОПР's lines and their sources |
| `references/controls.md` | the checks К (баланс) and О (ОПР) |

`data/*.csv` are the forms' lines and the typical rules; the script reads them.
