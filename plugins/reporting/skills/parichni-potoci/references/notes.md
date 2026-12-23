# Приложението към ГФО — the notes, a Word document

„Приложение … .docx“ is the last part of the ГФО: who the firm is, its accounting
policy, what stands behind the lines of the баланс and the ОПР, and what the
figures do not show. `scripts/report.py --only notes` writes it, with the
questions it needs answered.

## Contents
1. What it starts from
2. The document, and the colours in it
3. The questions
4. The answers, given in the conversation
5. The document given back
6. The tables
7. The finer rows, and whose row an account is
8. The related parties
9. What contradicts
10. The kinds of firms
11. The client's answers (annual.json), and the next year
12. What it does not do yet

## 1. What it starts from

**Only from a ГФО the accountant went through and gave back** (`workflow.md`
§8), for the whole year up to 31.12. The script refuses when there is no checked
ГФО, when the books give other figures by now, when the exports are not of a
whole year, or when there is no ОПР. Say what is missing in plain words and offer
to do it. Do not look for a way around it.

- **Without last year's ОПР in the ГФО** the приложение has no comparatives for
  the income and the costs, and stays a draft. The ОПР of the year before goes
  into the client's file (`outputs.md` §4), the ГФО is built and checked again.
- **The ОПП.** The policy has a paragraph on it only when the client's ОПП was
  checked too. It says what that report does (the interest, the dividends, the
  VAT of the assets), so the two cannot contradict each other.
- A medium or a large firm presents an ОСК and an ОПП as well: the checks say
  when one is not checked yet.

What was said of the ГФО with „?“ when it was checked is only counted here
(„казани са с ГФО, който е прегледан“): do not go through it again.

## 2. The document, and the colours in it

| in the document | what it is |
|---|---|
| plain text and figures | from the checked ГФО, from the client's file, or answered |
| yellow, with a comment | a proposal: the comment says where it comes from. Left as it is, it counts as confirmed when the document comes back |
| yellow „[…]“ | nobody can tell but the accountant: they write over it |
| the table „За уточняване“, at the end | the points the standards ask for only when there is something to say. „няма“ is proposed, and then the point is not in the document at all |

When nothing is yellow the document is ready: no colours, no comments, no table
at the end. `report.py` says so: „готово — няма въпроси и предложения“. When some
answers contradict each other it adds „НЕ СЕ ВРЪЗВА: 2“ (§9).

**Its text is a proposal too.** Any sentence may be changed, taken out or added to,
for this client; it stays so for the next years. Only the figures are not changed
in it: they are the ГФО's, and are changed there.

**The numbers of the points** („3.8“) follow what is in the document: a firm
without stock has no point for it, and the next ones move up. In what the script
prints, „т. 3.8 „Приходи““ is the point with this number in the document of now.

**It is published** with the ГФО in Търговския регистър. No ЕГН, birth dates or
home addresses: the script refuses them.

## 3. The questions

`report.py --only notes` prints them in three groups. In each they stand by topic:
what one paper or one person answers is together.

| group | what to do |
|---|---|
| Без отговор | ask, or find it in a document. „иска“ says what an answer is, „виж“ where it stands |
| Предложено — да се потвърди | show the proposals together; the accountant says which are not so |
| Само когато има | one question for all of them: „Има ли някое от тези?“ |

After them come the open figures and rows of the tables (§6–7), the accountant's
own sentences from last year that have to be read again (§11), the accounts that
may be a related party's (§8), and what contradicts (§9).

**Some proposals state a fact** — the firm will go on, the stock was counted, the
customers confirmed their balances, nothing is pledged, there was nothing with a
related party, nothing happened after the date. The plugin proposes the usual
sentence; only the accountant or the manager knows whether it is true. Never
confirm one yourself, and never on silence.

**When the figures or another answer speak against the usual sentence, it is not
proposed**: a loan and nothing said of its security, a negative capital, a blocked
account, a profit and no tax charged, a tax loss and no deferred tax for it, an
account in the manager's name, a guarantee named in another answer, something there
was last year. The question then says why it is open.

What a document answers. Ask for the ones that the open questions name:

| topic, document | questions |
|---|---|
| фирмата — Търговски регистър | вписано, адрес, дейност, дялове, собственици, управител |
| дълготрайните активи — САП | норми, амортизирани, други-нма, обезценка |
| счетоводната политика | праг, остатъчна, амортизация, запаси-метод, преоценка, производство-база, имоти-модел |
| заеми, обезпечения и гаранции — договорите, погасителните планове | тежести, обезпечени, над5, заем-даден, заеми-условия, лизинг, гаранции |
| персоналът — отчетът за труда, справката за отпуските | персонал, персонал-преди, персонал-категории, отпуски |
| данъкът върху печалбата — ГДД по чл. 92 | данъчен-резултат, увеличения, намаления, авансови, довнасяне, временни-разлики |
| финансиранията — договорът | финансирания, финансирания-условия |
| миналогодишното приложение | the policy, персонал-преди, данъчен-резултат-преди, the comparatives of the finer rows |

Read the document where it lies, and propose the answer with its page: „По САП,
стр. 2: сградите са 4 %. Така ли да е?“. A contract is read itself, not a list of
contracts; the balance of the loan is compared with its limit and its plan.

**When a document and the books disagree**, say both figures and where each stands.
If the books are wrong they are corrected, the ГФО is checked again and the
приложение built again, with the answers kept. If the document is of another date or
another scope, the accountant says so. Never write the one over the other.

„Веднъж“ and „всяка година“ (`data/notes-questions.csv`): the policy, the form,
the owners, the activity are asked once for the client. The staff, the pledges,
the tax, the related parties, the events after the date are asked every year.

## 4. The answers, given in the conversation

Write them as JSON in the working folder and run:

```
python "<skill-dir>/scripts/report.py" <the same exports> --clients "<work>/scheti-clients" --eik <ЕИК> --only notes --answers "<work>/отговори.json" --by "<who answers>" [--save]
```

```json
{
  "answers": {
    "персонал": "14",
    "увеличения": "24 318,20 евро",
    "тежести": "Сградата е ипотекирана по банков кредит; балансовата ѝ стойност е 210 хил. евро.",
    "ангажименти": "няма",
    "собственици": [["Съдружник Първи", "25 000 евро — 50 на сто"], ["Съдружник Втори", "25 000 евро — 50 на сто"]]
  },
  "confirm": ["управител", "съставител", "банки"],
  "cells": {"услуги": {"наеми": {"2": "24 318,20 евро"}}},
  "rows": [{"table": "услуги", "account": "6029", "analytic": "", "row": "Сондажни работи"}],
  "texts": {"политика-разходи-1": "Разходите се признават в месеца, за който се отнасят."},
  "waiting": ["По договора лимитът на кредита е 300 000 евро, а салдото е 320 000: счетоводителят ще провери."]
}
```

- `answers`: by code. A sentence, a word, a number, a date or „няма“, as the question
  asks; a table is a list of rows.
- `confirm`: the codes of the proposals that are true. `true` confirms every one
  that is left, the proposed figures and the new rows of the tables too: **only after
  the accountant has seen all of them and agreed.** It is no yes to what has an answer
  in the same file, taken or not, nor to a sentence that `texts` leaves out there. What
  can be proposed only after these answers is shown the next time. One figure or row
  alone is confirmed by giving it in `cells` or `rows`.
- `cells`: a figure in an open place of a table, by the table and the row; „1“ is the
  year, „2“ the year before. A figure alone is of the year before.
- `rows`: which row an account goes to (§7), or whose it is (§8).
- `texts`: the accountant's own wording of a sentence, by its name; `""` leaves it
  out — a proposed one too — and `null` brings back the plugin's text.
- `waiting`: what is put off for the next conversation. It is not in the document. The
  script prints it first the next time; the list given replaces the one before, `[]`
  empties it.
- `--by` may be left out: do not hold up an answer for a name.

**Amounts are written as they were given.** With cents, or with the currency from
10 000 on, an amount is exact: the script makes it thousands and shows what it was
(„[увеличения] 24 хил. евро (от „24 318,20 евро“)“). „24“ and „24 хил. евро“ are
thousands. An exact amount in leva goes by the fixed rate. What may be either
(„200000“ alone, „500 евро“) and thousands in the other currency are given back as a
question. Never round or convert one by hand.

**The names of the sentences and the tables are words**, and the numbers in the
document are not names. To change a sentence, write the printed number in the place
of its name (`"texts": {"3.8": "…"}`), without `--save`: the script takes nothing and
lists the sentences there with their names. The same goes for a table in `cells` and
`rows`. After a changed sentence it shows the one it replaces: check that it is the
one the accountant meant.

Without `--save` it shows what it understood, says „НЕ Е ЗАПИСАНО“ and ends with
code 1; that is not an error. Show it to the accountant when the answers came from a
document or were not said word for word. With `--save` they are the client's; then
build the document again. Code 1 with „ЗАПИСАНО“ means that something was not taken,
or has to be asked again; the rest is kept.

| the script says | what to do |
|---|---|
| НЕ СЕ ВЗЕМА … „иска число“, „иска едно от“, „иска дата“ | the answer does not fit the question: ask again |
| „200000“ — 200 хил. евро ли са, или 200 000 хил. евро? | ask, and give it back with its cents or with „хил.“ |
| закръглена е и в друга валута | ask for the exact amount |
| числото е от книгите | a figure of the ГФО is changed in the ГФО, which is checked again |
| няма изречение с такова име, няма такава (таблица) | take the name from the list after it |
| точката я няма в този документ | the firm has nothing for it, or it was left out |
| „няма“ не е отговор на този въпрос; за да отпадне изречението: texts {…} | when the accountant does not want the sentence, give that; else ask what is so |
| Не е потвърдено — пита се отново | with the other answers the proposal has become another one: show the new one |
| НЕ СЕ ВРЪЗВА | §9 |

## 5. The document given back

The accountant may answer in Word instead: over the yellow places, in „За
уточняване“, in the text. Then:

```
python "<skill-dir>/scripts/report.py" <the same exports> --clients "<work>/scheti-clients" --eik <ЕИК> --checked "<Приложение …>.docx" --by "<who went through it>" [--save]
```

It must be the file the plugin made, saved in Word as .docx. The script finds each
answer by a hidden mark, not by its place.

| the script says | what it is |
|---|---|
| Отговорено | written over a yellow place, a changed or an added sentence, a point taken out, a row's new name |
| Потвърдено — оставено, както е предложено | the yellow ones left as they were. Say it when you show them |
| НЕ СЕ ВЗЕМА | a changed figure of the ГФО, an added row in a table, a deleted answer, ЕГН … The rest is taken |
| Бележки в документа | the accountant's comments, and changes nobody accepted: read them and do what they ask |
| Без отговор остават | still to be answered |

After the accountant's word run it with `--save`, and build again. The file they
saved stays; the new one is „… (2)“.

## 6. The tables

Chapters 4 and 5 open the lines of the баланс and the ОПР.

- **A row comes from a line.** Every line with an amount in either year has its
  row, and a row without an amount is not there. So a line cannot be forgotten.
- **The thousands are the checked ГФО's.** The finer rows share a line's
  thousands by the largest remainder, so every table gives its line exactly.
- **The movements** (the fixed assets, the provisions, the grants) are start +
  what came − what went = end, from the entries. The depreciation charged has the
  thousands of the ОПР; where the rounding leaves no way to that, it is said.
- **The year before.** The finer rows of the баланс come from the opening
  balances. Those of the ОПР are not in this year's books. They come from last
  year's приложение when the plugin made it. The first year there are three ways:
  1. last year's exports, once: `--only notes --last-year "<ведомост>.XLS"
     --last-year "<хронология>.XLS" --save`. The same rules open them;
  2. last year's приложение: give the figures in `cells`;
  3. they stay open, and the document stays a draft.
- **„в т.ч. свързани с пенсии“ of the year before** is open when last year's ОПР in
  the client's file does not have it and this year's does: it is not taken for zero.
- **The part after one year** of the loans and of the leasing is one figure in the
  ГФО. The leasing's part is proposed and asked; the plan has it.
- **Cash that is not free** (blocked, pledged, for a letter of credit) has a row of
  its own, „Парични средства с ограничено ползване“. An account whose name says it
  goes there by itself; for another one say it with a rule (table „пари“, row
  „ограничени“).

## 7. The finer rows, and whose row an account is

By the first of these that holds (`data/notes-rows.csv`):
1. the client's own choice (`rows`);
2. the words in the name of the analytic or the account: „наем“, „горив“,
   „лизинг“, „застрах“ …;
3. its number, where that says enough;
4. „Други“.

In the materials and the external services (tables „материали“ and „услуги“) an
account of a kind the plugin does not know, and large enough, gets a row of its own
with its name: „нов ред … — свой ред ли да е?“. In the receivables and the liabilities
(„вземания“, „задължения“) a large account under „Други“ is pointed out: it may need
a row.

A choice names the table, the account (an analytic when it is about one partner)
and the row, by its name in the document or its code; in „материали“ and „услуги“ a
new name makes a new row. It holds for the next years too.

## 8. The related parties

The question „свързани“ is asked every year: name, ЕИК, what the relation is. The
plugin proposes whom it sees: the owners, the manager, the partners of the
accounts for shares and for the owners. The accountant adds those with control
even when there were no transactions with them (СС 24).

The settlements with them come from the partners' analytics on the receivables, the
liabilities and the loans: start, arisen, paid, end, with the VAT. They are found by
the name.

- **„На свързано лице ли са и на кое“** — an account that nobody in the list has: a
  related party's by what it is (221, 222, 425, 426, 493), with a name that only
  resembles one, or without partners (496 for the interest on a loan, 499). So after a
  new list, look at this line: „425 Съдружник“ may be one of the owners you have just
  named, and its amounts are in no table until a rule says whose they are.
- **„без-сделки“** — the parties the books show nothing with. That there was nothing
  is a statement: it is proposed, yellow, and stands in the document only after
  somebody's yes. „да“ is an answer; so is a sentence of their own. When it says
  „няма ги в партидите“, ask whether the books write the name otherwise; when it says
  „първо се казва на кое от лицата е …“, the rule comes first (both may be in one
  file).
- **„свързани-условия“** — what the accounts do not show: a guarantee, the sale of an
  asset. A contribution in kind is proposed as the entries have it.

The rule for whose an account is, in the table „сделки“:

```json
{"rows": [{"table": "сделки", "account": "496", "analytic": "", "row": "Дъщерно ООД"},
          {"table": "сделки", "account": "4991", "analytic": "Иванов", "row": "–"}]}
```

„–“ means that it is nobody's. What the balance is („предоставен заем“, „вземане по
продажби“ …) follows from the account; for one kept on 498 or 499 say its row among
the receivables or the liabilities (`{"table": "вземания", "account": "499",
"analytic": "…", "row": "заеми"}`), and the settlement is named by it.

## 9. What contradicts

„НЕ СЕ ВРЪЗВА“ comes with the questions, after the answers, and on top of a finished
document. The script does not choose: it says where, and both sides.

| what | whose it usually is |
|---|---|
| the shares by their nominal value do not give the capital; the owners' parts are not 100 % | a number read wrong from the register, or a change of the capital that is not booked |
| „не е част от група“, and the баланс has balances with firms of a group | the answer, or the line of the account in the ГФО (`sapostavyane`) |
| a related party is „смесено“ or „асоциирано“, and its shares are on the line of the group (or the other way about) | the same |
| the accounting result with the increases and the decreases does not give the tax result; two thousand are left to the rounding | ГДД, part V: one of the three |
| the current tax in the ОПР is not 10 % of the tax result | a tax not charged: the books, and the ГФО again; or a relief, which is said in the document |
| no guarantees, and another answer names one | the answer |
| no related parties, and there are accounts of such (221, 222, 425, 426, 493) | the answer |
| such an account is in no row of the settlements | a rule says whose it is (§8) |

Say it in plain words and ask which side is right. A wrong answer is given again; a
wrong figure is corrected in the ГФО. The document can be built with a contradiction
in it, but do not hand it over as ready without having said it.

The script sees only these. What you see yourself — a loan over the limit in its
contract, a rate that does not give the year's depreciation, a grant for a machine on
the account for current activity — say it in the same way, and keep it in `waiting`
until it is settled.

## 10. The kinds of firms

- **The category** decides what must be told (`annual-report.md` §3–4). It is
  proposed from the assets, the revenue and the staff, and confirmed. It changes
  only after two years in a row outside the old one: the plugin says when the
  figures give another.
- **Micro**: „обхват“ asks for the whole приложение or only the note under the
  баланс (СС 1, т. 24.3): the contingent liabilities, the advances and loans to the
  management, the own shares.
- **Medium and large**: more points come in by themselves — the staff by kind, how
  the deferred taxes moved, the holdings of 20 % and over, issued securities, the
  pay of the management; for the large also the revenue by market and the auditor's
  fees.
- **Investment property** (224): its own point in the policy with the model, and its
  fair value under the assets (СС 40). A depreciation of its own (243) tells the
  model.
- **A sole trader, a cooperative, АД**: the words follow the legal form
  („собственик“, „кооперацията“, „изпълнителен директор“). A sole trader has no
  corporate tax in it.

## 11. The client's answers (annual.json), and the next year

`scheti-clients/<ЕИК>/annual.json`, beside the ГОД's part (`god-nsi.md` §7):

```json
{"notes": {
  "once": {"праг": "358 евро"},
  "rules": [{"table": "услуги", "account": "6029", "analytic": "", "row": "=Сондажни работи"}],
  "texts": {"политика-разходи-1": {"text": "…", "year": 2026}},
  "added": [{"id": "д1", "after": "баланс-вземания-2", "text": "…", "year": 2026}],
  "years": {"2026": {"answers": {"персонал": "14"}, "cells": {}, "values": {}, "waiting": []}}
}}
```

The script writes it; change it through the answers (§4), not by hand. The client's
history (`outputs.md` §6) says when it was answered and which questions, never what.

The next year:
- what is asked once is there, plain;
- what is asked every year is proposed again with last year's answer, or shown
  beside the open question when it has an amount in it. Where there was something
  last year, „няма“ is not proposed: „за 2025 г. е имало“;
- last year's own figures (the staff, the tax result, the finer rows) are the
  comparatives;
- the accountant's own sentences hold when they are policy. Those with a figure in
  them, or about the year, are asked about again;
- **2026 is the first year in euro.** Last year's amounts are converted by the
  plugin. What was answered in leva and holds for years (the capital, the
  threshold) is asked about once more, and the text says why the currency changed.
  In the приложение for 2025 the euro stands among the events after the date.

## 12. What it does not do yet

- The доклад за дейността.
- The abbreviated forms (ВО-02), a consolidated report, a firm on МСС.
- A logo or the office's own wording for all its clients: for one client the text
  is changed in the document and stays.
