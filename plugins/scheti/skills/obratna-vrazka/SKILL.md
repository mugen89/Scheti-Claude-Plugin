---
name: obratna-vrazka
description: Records and returns the accountants' feedback on the plugin's work — what was wrong, the right treatment, the reason and whether it holds for one document, one client or all clients — and exports the whole log as an Excel file (with a JSON copy) to send to the plugin's developer for review. Use it whenever an accountant says „искам да дам обратна връзка“, „запиши, че…“, „изпрати обратната връзка“, „дай ми лога“, „експортирай забележките“, „какво сме записали като грешки“, or asks how to report a problem with the plugin — even without naming the plugin. During a conversion the skills record feedback themselves; this skill also exports it.
---

# Обратна връзка — запис и износ за разработчика

Every correction an accountant makes teaches the plugin. The conversion skills
record each one as they go (`references/interaction.md` §7). This skill
records feedback given outside a conversion, and exports the whole log for
the plugin's developer.

**Talk to the user in Bulgarian**, briefly.

## Scripts

In `scripts/` next to this file (`<skill-dir>` — this skill's base directory,
shown when the skill loads). Python 3.8+, nothing online. The log is
`scheti-clients/_feedback/feedback.jsonl` in the working folder. `--root`
names the `scheti-clients` folder. By default the script uses the nearest one
in the current folder or up to 3 folders above.

| script | does |
|--------|------|
| `feedback.py add <entry>.json` | record one entry (numbered F-0001, F-0002 …) |
| `feedback.py list [--client <ЕИК>]` | the entries |
| `feedback.py export [--out <file>.xlsx] [--since дд.мм.гггг] [--anonymize]` | the log as a workbook, with a `.json` copy, for the developer |

## Recording feedback

When the accountant reports a problem, an idea or a result that was right:

1. Ask only what is missing, in one message:
   - what exactly — which client, which file, which document, which field or
     account;
   - what the right treatment is;
   - why — the rule or the case;
   - whether it holds for this document, this client or all clients.
2. Write the entry as JSON in the working folder. The fields are in
   `feedback.py`: `type` (грешка / предложение / добре), `skill`, `client`
   (`eik` and `name`), `file`, `document`, `field`, `what`, `correct`,
   `reason`, `scope` (документ / клиент / всички), `done`.
3. Run `python <skill-dir>/scripts/feedback.py add "<work>/feedback.json"`.
   Confirm in one line: „Записах го като F-0012.“
4. If it can be fixed now — a file to build again, a profile to update — offer
   it. A conversion skill (prihodi, razhodi, protokoli) does the fix.

## Exporting for the developer

1. Run `feedback.py export`. By default it writes
   `obratna-vrazka_<дата>.xlsx` (with the `.json` beside it) in the working
   folder. `--since` limits it to recent entries.
2. The log names the clients (ЕИК, name), the files and the documents: it is
   for use inside the office. If the accountant will send it outside the
   office, use `--anonymize`: clients become „клиент 1, 2 …“.
3. Hand over: where the files are, how many entries of each type, and one
   line: „Изпратете двата файла на разработчика.“

## Good to know

- The log only grows. To withdraw an entry, record a new one that says so;
  never edit the file by hand.
- Nothing is sent anywhere by the plugin: the accountant sends the export.
- `clients.py show <ЕИК>` lists one client's feedback with its history.

## References

| when | read |
|------|------|
| how feedback is asked for and recorded during a conversion | `references/interaction.md` §7 |
