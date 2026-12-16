---
name: klienti
description: Shows and keeps the office's clients the plugin has worked with — every client by its ЕИК, with the import files made (продажби, покупки, протоколи, банка), the accounts each client books, its profile and decisions, its Сметкоплан and the feedback recorded — from the scheti-clients folder in the working folder. Also imports a client's Сметкоплан (chart of accounts) so later conversions are checked against it. Use it whenever an accountant asks „кои клиенти сме обработвали“, „покажи клиентите“, „какво сме правили за фирма …“, „какви сметки ползва клиентът“, „ето сметкоплана на клиента“, or wants to see or correct what the plugin remembers about a client — even without naming the plugin.
---

# Клиентите — кои са, какво е правено, сметкоплан

The plugin remembers every client it converts, by ЕИК. The records are in the
working folder's `scheti-clients/`:
- the profile (accounts, folder, operations, decisions);
- every import file made, with the accounts it booked;
- the client's Сметкоплан;
- whose the IBANs in its bank statements are;
- the feedback recorded.

This skill shows and maintains those records. The ЕИК is the key: it is the
BULSTAT line of every import file, and clients are never mixed.

**Talk to the user in Bulgarian**, briefly (`references/interaction.md`).

## Scripts

In `scripts/` next to this file (`<skill-dir>` — this skill's base directory,
shown when the skill loads). Python 3.8+, nothing to install, nothing online.
`--root` names the `scheti-clients` folder. By default the script uses the
nearest one in the current folder or up to 3 folders above.

| script | does |
|--------|------|
| `clients.py list` | every client: ЕИК, name, last import, import files by kind, profile, Сметкоплан, feedback |
| `clients.py show <ЕИК>` | one client: the profile's settings and notes, the import files made, the accounts booked by kind, the Сметкоплан, the feedback |
| `clients.py chart <ЕИК> --file <file> [--account-col A] [--name-col B] [--sheet S] [--first-row N]` | keep the client's Сметкоплан |
| `clients.py name <ЕИК> "<име>"` | the client's name, when no import file gives it |
| `feedback.py list --client <ЕИК>` | the feedback recorded for the client |
| `inspect_input.py <file>` | the columns of a Сметкоплан file, when they are not clear |

## What the accountant asks, and what to do

- **„Кои клиенти сме обработвали?“** Run `clients.py list` and show the table.
  Add one line on what stands out: clients without a profile, without a
  Сметкоплан, or with feedback.
- **„Какво сме правили за …?“** Find the ЕИК (from the name in the list, or
  ask), run `clients.py show <ЕИК>`, and summarise in a few lines:
  - the settings;
  - the last import files;
  - the accounts usually booked;
  - the decisions and the feedback.
- **„Ето сметкоплана на клиента“** (a file exported from Счетоводство Плюс or
  the client's own list):
  1. Run `clients.py chart <ЕИК> --file <file>`. It finds the column of
     account numbers (3 to 6 digits) and the names beside it. If it picks
     wrongly, run `inspect_input.py` and pass `--account-col` and `--name-col`.
  2. Report how many accounts were kept and the first few.
  3. Report the accounts the earlier import files booked that the Сметкоплан
     does not have. Each one is a question.
  4. From then on, `build.py` flags every account that is not in the
     Сметкоплан (U-07, `references/unusual.md`).
- **A long history or a reconciliation.** Delegate to the sub-agent
  `scheti:client-keeper` when the app offers it. Give it the scripts folder,
  the `scheti-clients` folder and the task, and relay its brief.
- **Correct a record.** Change a profile only with the accountant's
  agreement, and say what changed (`references/profile-format.md`). The
  history is written by `build.py`: a file built again replaces its own entry.

## Good to know

- The records are only in the working folder. A new folder starts empty, so
  the accountant should work in the same folder and keep `scheti-clients`.
  Say this once when the list is empty.
- Every conversion records itself when `build.py` runs with
  `--clients "<work>/scheti-clients"` (`references/interaction.md` §6).
- No client data leaves the computer.
- To convert for a client: prihodi, razhodi, protokoli, banka. To check partners:
  eik-check. Feedback: obratna-vrazka.

## References

| when | read |
|------|------|
| what a profile holds; the folder layout | `references/profile-format.md` |
| how a client's records are used in a conversion | `references/interaction.md` §6 |
| what is checked against the Сметкоплан and the history | `references/unusual.md` |
