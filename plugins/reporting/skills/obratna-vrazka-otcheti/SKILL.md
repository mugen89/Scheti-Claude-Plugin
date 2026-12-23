---
name: obratna-vrazka-otcheti
description: Shows and exports what the reports plugin has done for each client and what the accountants said about it — every client with its reports (баланс, ОПР, the Съпоставяне workbook, the expandable report), each report built with its failed checks and open questions, every workbook read back and rule saved, every export it could not read — records the accountants' feedback and decisions on the reports (what was wrong, the right treatment, why, for whom), and exports the whole log as an Excel file with a JSON copy to send to the plugin's developer. Use it whenever an accountant says „обратна връзка за отчетите“, „запиши, че редът е грешен“, „изпрати лога на отчетите“, „какви отчети сме правили за …“, „кои клиенти имат отчети“, „историята на отчетите“, or asks how to report a problem with a баланс or an ОПР — even without naming the plugin. For feedback on import files use obratna-vrazka of the import plugin.
---

# Обратна връзка и история на отчетите

The plugin is tested on real clients, and that is where its edge cases are
found. Everything it does for a client is recorded in the client's history by
`report.py`; every correction, decision and remark of the accountant is recorded
as feedback (`references/workflow.md` §6). This skill shows both, records
feedback given outside a report, and exports the log for the plugin's developer.

**Talk to the user in Bulgarian**, briefly.

## Scripts

In `scripts/` next to this file (`<skill-dir>` — this skill's base directory,
shown when the skill loads). Python 3.8+, nothing to install, nothing online.
The records are in the working folder's `scheti-clients/` (`<work>` is the
user's working folder): give every command `--clients "<work>/scheti-clients"`.
Without it the script takes the nearest `scheti-clients` from the current
folder or up to 3 folders above.
- `scheti-clients/<ЕИК>/reporting-history.jsonl` — every run of `report.py`
  for the client;
- `scheti-clients/_feedback/reporting-feedback.jsonl` — the feedback and the
  decisions, numbered R-0001, R-0002 …

| script | does |
|---|---|
| `report_log.py clients` | the clients with reports: ЕИК, name, last report with its ✗ and ?, own rules, feedback |
| `report_log.py show <ЕИК> [--all]` | one client: its rules, its history (the last 15, or all), the last report's open points, its feedback |
| `report_log.py add <entry>.json` | record feedback or a decision |
| `report_log.py list [--client <ЕИК>]` | the feedback |
| `report_log.py export [--out <file>.xlsx] [--since дд.мм.гггг] [--client <ЕИК>] [--anonymize] [--hide <текст> …]` | the log as a workbook, with a `.json` copy, for the developer |

## What the accountant asks, and what to do

- **„Кои клиенти имат отчети?“** Run `clients` and show the table. Add one line
  on what stands out: a last report with ✗, many open questions, feedback.
- **„Какво сме правили за …?“** Find the ЕИК (from `clients`, or ask), run
  `show <ЕИК>`, and summarise in a few lines: the client's own rules, the last
  reports, what was left open, the feedback.
- **A problem, an idea, a result that was right.** Record it as in
  `workflow.md` §6:
  1. ask only what is missing, in one message — what exactly (line, account,
     partner, figure), the right treatment, why, whether it holds for this
     report, this client or all clients, and who says it (once per conversation:
     several people test the plugin);
  2. write the entry as JSON in the working folder (the fields are in the
     docstring of `report_log.py`) and run
     `python "<skill-dir>/scripts/report_log.py" add "<work>/entry.json" --clients "<work>/scheti-clients"`;
  3. confirm in one line: „Записах го като R-0012 — ще стигне до
     разработчика.“
  If it can be fixed now — a rule of the client, a report built again — offer
  it: `otcheti`, `sapostavyane` or `razgavaem-otchet` does the fix.
- **„Изпрати лога“, „дай ми обратната връзка“** — export it (below).

## Exporting for the developer

1. Run
   ```
   python "<skill-dir>/scripts/report_log.py" export --clients "<work>/scheti-clients" --out "<work>/obratna-vrazka-otcheti_<дата>.xlsx"
   ```
   It writes the workbook and a `.json` beside it. `--since` limits it to
   recent entries, `--client` to one client.
2. It holds:
   - „Обратна връзка“ — the entries;
   - „История“ — every report built (the date, the exports, the outputs, the
     totals, the failed checks and the questions), every workbook read back,
     every report given back (recorded as checked, or what stopped it), every
     export that could not be read, every failure;
   - „Правила“ — each client's own rules; the amounts the accountant gave stay
     out;
   - „За разработчика“ — what the export holds.
   Never the books; never a folder, only file names.
3. The log names the clients, their partners and the files: it is for use
   inside the office. If it will leave the office, use `--anonymize`: clients
   become „клиент 1, 2 …“ (also where their name or ЕИК stands in a text), the
   partners named in the checks and the rules „контрагент 1, 2 …“, who went
   through the reports „проверяващ 1, 2 …“, files „файл 1, 2 …“, numbers of 9–13
   digits „[номер]“. The amounts stay — the
   totals and the differences the checks name: they are what the developer
   needs to find the case.
4. After an anonymized export, read the `.json` yourself. A person's name, an
   address or a partner the script did not know may still be in a text. Export
   again with `--hide "<текст>"` for each (repeatable), and tell the user what
   you hid.
5. Hand over: where the two files are, how many entries of each kind and how
   many reports are in the history, and one line: „Изпратете двата файла на
   разработчика.“

## Good to know

- The history and the feedback only grow. To withdraw an entry, record a new
  one that says so; never edit the files by hand.
- Nothing is sent anywhere by the plugin: the accountant sends the export.
- The records live in the working folder's `scheti-clients/` (the same client
  folders as the import plugin's): working in the same folder keeps the history
  going. Say it once when the list is empty.
- Feedback on the import files (продажби, покупки, протоколи, банка) goes to
  `obratna-vrazka` of the import plugin, not here.

## References

| file | read it for |
|---|---|
| `references/workflow.md` | §5 the client's file and history; §6 how feedback and decisions are asked for and recorded |
| `references/outputs.md` | the outputs the feedback is about; the client's file (§4); what the history keeps (§6) |
