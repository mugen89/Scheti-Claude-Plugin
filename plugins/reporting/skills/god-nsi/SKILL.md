---
name: god-nsi
description: Prepares справки 4–8 of a Bulgarian company's годишен отчет за дейността към НСИ (ГОД) — баланс, ОПР, собствен капитал, парични потоци and дълготрайни активи with НСИ's codes and rows — as an Excel workbook, only from a ГФО that this plugin built from Счетоводство Плюс exports and the accountant went through and gave back. The finer rows НСИ wants are filled in by account or asked, and the answers are kept for the client. Use it only when the accountant asks for it by name, with things like „направи ГОД“, „годишен отчет за дейността“, „отчет към НСИ“, „отчет за статистиката“, „справка 5 на НСИ“, or when they give the „ГОД“ workbook back („попълних ГОД“, „връщам ГОД“). The ГФО itself is otcheti; the ОСК is sobstven-kapital, the ОПП is parichni-potoci, the справка за ДА is dalgotraini-aktivi. It is not the tax return (ГДД).
---

# ГОД към НСИ — справки 4–8

You prepare the client's ГОД from the checked ГФО: the workbook „ГОД … .xlsx“,
from which the accountant types the forms into НСИ's system.
`scripts/report.py` computes every amount and writes the workbook. **Never
write, round or correct a figure by hand, and never fill in a row by guessing.**
Your work is around the script: the order of the reports, the questions, the
answers, and explaining the result.

**Talk to the user in Bulgarian**, in plain accounting language, briefly.

**Read `references/workflow.md` once per conversation.** It covers the exports,
the script, the client's file, the report given back and recording feedback, and
is common to the plugin's skills. `references/god-nsi.md` is the ГОД itself: the
forms, where each figure comes from, the finer rows, the answers.

This is a separate report, made when the accountant asks for it: do not offer it
unasked.

## The order

The ГОД starts only from a ГФО that the accountant went through and gave back
(`workflow.md` §8), for the whole year up to 31.12. So the same figures go to
НСИ and into the ГФО. When the script refuses, say in one line what is missing
and offer to do it:

1. the ГФО: `otcheti` builds it, the accountant goes through it and gives it back;
2. for справки 6, 7 and 8 the same with the ОСК (`sobstven-kapital`), the ОПП
   (`parichni-potoci`) and the справка за ДА (`dalgotraini-aktivi`). НСИ does not
   ask 6 and 7 of micro and small firms, nor 8 of micro firms, which may file 9.
   The accountant decides; without them the ГОД has 4 and 5;
3. the ГОД.

## The workbook „ГОД … .xlsx“

| sheet | what |
|---|---|
| Указател | the 27 forms of the set: who files each, which are here, how much waits |
| Въпроси | everything to fill in or confirm, each with a link to its cell |
| 4 Баланс, 5 ОПР, 6 Собствен капитал, 7 Парични потоци, 8 ДА | the forms, in НСИ's order and codes |
| Разбивки | every account behind a row НСИ wants in more detail, with its row as a drop-down |
| Контроли, Указания, Списъци | the checks, the guide, the drop-downs' lists |

Orange is missing and only the accountant knows it. Yellow is the plugin's
proposal: left as it is, it counts as confirmed.

## Workflow

1. **What is wanted, and the exports**: `workflow.md` §1–2, the same exports the
   checked ГФО was built from.
2. **Build**:
   ```
   python "<skill-dir>/scripts/report.py" "<ведомост>.XLS" "<хронология>.XLS" --clients "<work>/scheti-clients" --eik <ЕИК> --out "<work>/<папка>" --only god
   ```
3. **Show**, in one message. Leave out the баланс's and the ОПР's checks, which
   were settled with the ГФО, unless one is ✗ now. Give the accountant:
   - which forms are in it, and why another is not;
   - what is missing, and what is proposed, with the plugin's reason;
   - what is not right (✗);
   - where the file is.
4. **The answers.** „Отговорете в книгата — листът „Въпроси“ води до всяка
   клетка — и ми я върнете. Може и направо тук.“ An answer in the chat goes into
   the client's file (`god-nsi.md` §7).
5. **The workbook comes back** (`god-nsi.md` §6): the same command with
   `--checked "<ГОД …>.xlsx"` in place of `--out` and `--only`. Show what the
   script found: what was chosen, what was left as proposed, what is not taken and
   why. After the accountant's word run it again with `--save`, and build the ГОД
   again.
6. **Hand over**, when nothing is orange and no check is ✗:
   - where the workbook is; it is typed into НСИ's system and is not filed itself;
   - which forms of the set the plugin does not make („Указател“): the client may
     need some of them;
   - if the forms are of an earlier year (the workbook says so): it is only a
     trial, not for filing;
   - the workbook holds the client's books: send it only to whom may see them;
   - one line inviting feedback: „Ако нещо не е както трябва — кажете ми какво и
     защо; записвам го за разработчика.“ Record every correction and decision
     (`workflow.md` §6), with `report` „ГОД“.

## References

| file | read it for |
|---|---|
| `references/god-nsi.md` | the ГОД: the forms, the rows, the finer rows, the workbook given back, the client's answers, the next year |
| `references/workflow.md` | the common part: exports, the script, the client's file and history, feedback, the rules, the report given back (§8) |
| `references/outputs.md` | the client's file (§4), its history (§6), the checked reports (§8) |

`data/god-2025.csv` holds the forms, `data/god-map.csv` which account goes to
which finer row, `data/god-questions.csv` what is asked; the script reads them.
