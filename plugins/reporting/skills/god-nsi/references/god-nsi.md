# The ГОД към НСИ — the yearly report on the firm's activity

„ГОД … .xlsx“ holds справки 4–8 of the ГОД as НСИ has them: its rows, codes and
order. The accountant types them into НСИ's system from it; the workbook itself
is not filed. `scripts/report.py --only god` writes it.

## Contents
1. What it starts from
2. The forms
3. A row, and where its figure comes from
4. The finer rows
5. The workbook
6. The workbook given back
7. The client's answers (annual.json)
8. The next year, and a new set of forms
9. What it does not do yet

## 1. What it starts from

**Only from a ГФО the accountant went through and gave back** (`workflow.md`
§8), so that the ГФО and the ГОД have the same figures. The script refuses when:
- there is no checked ГФО at that date;
- the books give other figures by now than the checked ones: the ГФО is built,
  gone through and given back again;
- the exports do not end on 31.12., or do not start on 01.01.

Say what is missing in plain words and offer to do it. Do not look for a way
around it.

Справки 6, 7 and 8 rest on the ОСК, the ОПП and the справка за ДА. Each is in the
workbook when its own report was checked too. Without it the workbook is still
made, and „Указател“ says why the form is not there.

## 2. The forms

| № | form | from | who files it |
|---|---|---|---|
| 4 | Счетоводен баланс | the баланс | every firm |
| 5 | ОПР | the ОПР | every firm |
| 6 | ОСК | `equity.md` | not micro and small firms |
| 7 | ОПП | `cash-flow.md` | not micro and small firms |
| 8 | ДА | `fixed-assets.md` | not micro firms: they may file справка 9 |

There is no short баланс or ОПР: micro and small firms fill in 4 and 5 in full.
„Указател“ lists the whole set of 27, with who files each. The others are filled
in without the plugin for now (§9).

It is the ГОД of a firm that prepares a баланс, is not a financial one and is on
НСС. НСИ has other reports for a firm without a баланс, an association or a
foundation, a firm in liquidation or insolvency, and a financial firm (ВО-22).

## 3. A row, and where its figure comes from

| the row | its figure |
|---|---|
| one of our lines | the checked report's thousands, never rounded again |
| a sum | a formula over НСИ's codes, compared with ours |
| finer: a part our line does not show | by account, or asked (§4) |
| „само … МСС“ | empty |

Columns 1 and 2 of справки 4 and 5 are the year and the year before.

- НСИ's „Текуща печалба“ (05600) is the баланс's (05700) plus the profit already
  distributed in advance (05601).
- Rents: НСИ has them in the services (15132, a part of 15130). In the ОПР of the
  ГФО 704 is in „Други приходи“ (П-4). „Контроли“ says so when the client has any;
  if they are the firm's activity, the line is changed in the ГФО (ВО-23).
- Young animals and animals for fattening are a part of „Незавършено
  производство“ (03121 of 03120).

## 4. The finer rows

**By account.** The accounts behind our line are known. Each goes to one of the
row's parts, or to none, by the first of these that holds:
1. the client's own choice, made in an earlier workbook;
2. the words in the name of the account or its analytic (`data/god-map.csv`):
   „отпуск“, „аванс“, „облигац“, „блокир“ …;
3. its number, where the number says enough (501, 503, 705, 706, 224 …);
4. the firm's legal form, for the capital: дялове or акции.

The exact amounts of the parts share the line's thousands by the largest
remainder, so they always give the line.

**Not by account.** 0 is proposed, or nothing (`data/god-questions.csv`):

| code | what | what the books show |
|---|---|---|
| 05121 | апортни вноски in the capital | the capital increased this year against an asset (group 2 or 3) is proposed |
| 05601 | the profit distributed in advance | proposed when the ОПР's result is larger than the баланс's |
| 07111, 07112 | convertible bonds, up to and over 1 year | known when the whole loan is on one side |
| 15310 | own-made assets that are construction | nothing |

Each finer figure has a state, in the workbook and in its colour:
- **сигурно** — no colour;
- **потвърди**, yellow — the plugin proposes it. Left as it is, it counts as
  confirmed when the workbook comes back;
- **липсва**, orange — only the accountant knows;
- **попълнено**, green — answered in the workbook.

What is asked once per client is not asked again: „—“ is an answer too („не е от
тях“). Column 2 of the finer rows of the ОПР comes from last year's ГОД. The first
year the plugin does not have it, so it is asked for.

## 5. The workbook

| sheet | what |
|---|---|
| Указател | the 27 forms: who files each, which are here, how much waits |
| Въпроси | everything to fill in or confirm, each with a link to its cell |
| 4 Баланс … 8 ДА | the forms. In 4 and 5 „ГФО“ and „Разлика“ show our figure beside НСИ's row |
| Разбивки | every account behind a finer row, with its row as a drop-down |
| Контроли | formulas: the forms against the ГФО and against each other |
| Указания, Списъци | how to work with it; the drop-downs' lists |

The accountant answers in it: a row in „Разбивки“, whole thousands in a yellow or
an orange cell. Справки 4 and 5 recalculate at once. The finer rows of справка 8
follow the same accounts after the workbook is given back.

A ✗ on „сбора на частите му“ means that an account in „Разбивки“ has no row yet.

## 6. The workbook given back

```
python "<skill-dir>/scripts/report.py" <the same exports> --clients "<work>/scheti-clients" --eik <ЕИК> --checked "<ГОД …>.xlsx" --by "<who went through it>" [--save]
```

Without `--save` it only lists what it found, and exits 1. With `--save` the
answers are the client's; then build again with `--only god`: the new workbook has
them in place and does not ask again.

| the script says | what it is, and what to do |
|---|---|
| Избрано в „Разбивки“, Въведено | the accountant's answers |
| Потвърдено — оставено, както е предложено | the yellow ones left as they were: from now on they are the client's. Say so when you show them |
| Изтрит избор | nothing is kept for it; ask which row it is |
| НЕ СЕ ВЗЕМА | a figure of the ГФО changed (it is changed there, and the ГФО is given back again); a sum typed over; an amount larger than its whole row (usually leva or euro in place of thousands); a text in place of a number. The rest is taken |
| Прегледаният отчет е друг | the workbook is from before the last checked ГФО: build it again |
| Бележки в книгата | read them, and do what they ask |
| Без отговор остават | still to be answered |

An answer in the chat is as good: write it into the client's file (§7), build
again, and show it for confirmation.

## 7. The client's answers (annual.json)

`scheti-clients/<ЕИК>/annual.json`, beside `reporting.json`:

```json
{"god": {
  "rules": [{"of": "03400", "account": "509", "analytic": "", "code": "03414", "note": "блокирана сметка"}],
  "years": {"2026": {"answers": {"05121": {"1": 2, "2": 0, "note": "апорт на машина"}}}}
}}
```

- `rules`: the part (`code`) of a row (`of`) an account goes to, or one analytic
  of it; „—“ for none. They hold every year.
- `answers`: thousands by code; „1“ is the year, „2“ the year before (in справка
  8, its columns).
- The script writes the rest itself: `of` in an answer (what the whole row was
  then), `values` (the finer rows as given back, next year's column 2),
  `currency`, `at`, `by`, `file`.

When the whole row is another by now, the answer stays and is asked about again.
A code that is not a part of the row, or an amount that is not whole thousands, is
refused with its place in the file. Keep what is in the file.

## 8. The next year, and a new set of forms

- Column 2 of the finer rows is last year's ГОД, when it was given back. The ГОД
  for 2025 is in thousand leva and the one for 2026 in thousand euro: the plugin
  converts its own; an amount typed from a filed one has to be divided by 1,95583.
- The forms are a table for each year (`data/god-2025.csv`). НСИ publishes the new
  set around the turn of the year. Until it is in the plugin, a later year uses
  the last table, and the workbook says that it is only a trial: do not file from
  it.

## 9. What it does not do yet

- The other forms of the set, and раздели II–VII of справка 5 and „по видове“ of
  справка 8. Do not fill them in from the books by yourself: say that they are
  not in the plugin yet, and record which ones the client needs (`workflow.md`
  §6).
- The other kinds of ГОД (§2), and a firm on МСС.
- A file for НСИ's system: the figures are typed in.
