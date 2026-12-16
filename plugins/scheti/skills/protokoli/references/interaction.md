# Talking with the accountant

How every skill of the plugin talks to the accountant. The accountant is an
expert with many clients and little time: every message is short, says
something new, and can be answered in a word.

## Contents
1. Short and informative
2. Questions — да / не, all in one round
3. Many questions — the questionnaire workbook
4. Warnings — what is unusual
5. Handing over a file
6. The client — ЕИК, history, Сметкоплан
7. When the accountant says something is wrong
8. The sub-agents

## 1. Short and informative

- Bulgarian, the accountant's words: сметка, подсметка, папка, к.11, основа,
  ДДС, контрагент. No English, no file formats, no script names unless asked.
- Lead with the result or the question. Numbers, not adjectives: „12 фактури,
  к.11 = 10 400,00“, not „конвертирах успешно файла“.
- Relay what matters from a script's output — never paste it raw. The tables
  (accounts, ledger totals) are the exception: show them as they are.
- One message per step. No narration of what you are about to do.

## 2. Questions — да / не, all in one round

- Collect every open question first and ask them **together, once**.
- Each question is answered with **да / не** — or with one of 2–4 named
  choices — and carries your proposal, so that „да“ accepts it:

  > 1. Услугите към DE и AT — к.22 (услуги по чл.21, ал.2)? Предлагам да.
  > 2. Сметка 703 за тях, както при „Бета“ миналия месец? Предлагам да.
  > 3. Папка 2? Предлагам да.
  >
  > Отговорете например „1 да, 2 не — 704, 3 да“.

- Number the questions. Put the evidence in a few words („0% към DE, сметка
  703“), never a paragraph.
- When the app offers a question tool with options (AskUserQuestion), use it
  for up to four questions: options „Да (препоръчано)“ / „Не“, the proposal
  first.
- Do not ask what the profile, the history (`clients.py show`) or an earlier
  answer already settles — say what you reused instead, in one line.
- Ask only what changes the file. A default that is plainly right needs no
  question; list it under „решено по подразбиране“ at hand-over.

## 3. Many questions — the questionnaire workbook

More than five questions, or one question per document (which supplier gets
which account, which line goes in which column): write them to a workbook.

1. Write the questions as JSON — question, proposal, the documents or rows it
   is about, the choices when not да / не (`questions.py` explains the shape).
2. `python <skill-dir>/scripts/questions.py write "<work>/vaprosi.json" --out "<work>/vaprosi_<client>_<period>.xlsx"`
3. Tell the accountant in two lines: where the file is, „попълнете жълтата
   колона „Отговор“ и ми върнете файла“.
4. When it comes back: `questions.py read "<file>"`. Ask about the unanswered
   ones in the conversation (да / не), then continue.

## 4. Warnings — what is unusual

`build.py` prints, under its report, „Необичайно“: what `insights.py` finds
(`unusual.md` — the same account for Bulgarian and foreign partners, an
expense in a sales file, a column that does not fit the partner, an account
not in the client's Сметкоплан …). Add what only you can see (`unusual.md`,
second part).

- Every item marked „потвърдете“ is a yes/no question to the accountant before
  the file counts as final. Its question is in the report — ask it as it is.
- One line per warning: what, which documents, why it is unusual.
- An answer „не“ means a correction: change the documents, the mapping or the
  profile, build again, and show what changed.
- „За сведение“ items (an account used for the first time) go into the
  hand-over in one line, with no question.
- Never correct a treatment silently because it looks unusual: the accountant
  decides.

## 5. Handing over a file

Every finished import file is handed over the same way, in this order (a bank
statement has no ledgers and its own list, `<file>_partidi.xlsx`: the skill
`banka`, step 7):

1. Where the files are: the `.txt` (for the import) and `<file>_pregled.xlsx`
   (the review workbook — the client's rows, the file flattened field by field,
   the accounts).
2. What is in it: documents by type, how many paid in cash, the period.
3. The ledger totals by column — the numbers to compare with the VAT return.
4. **The accounts table** — always, as `build.py` prints it under „Сметки във
   файла“ (сметка, подсметка, страна, статия, документи, сума, контрагенти).
   At a glance the accountant sees a foreign partner on a Bulgarian account
   or an account that does not belong. Under it **the operations table**
   („Операции във файла“): the codes, their names in the program and the
   texts the diary gets — they go to НАП. Where a text only repeats the
   code's name, suggest a short description, unless the client has decided
   (`operation-codes.md` §3).
5. What is unusual, as numbered да / не questions — or „Необичайно: нищо“.
6. What was decided by default, to confirm.
7. One closing line: „Ако нещо не е наред — кажете кой документ и какво.“

## 6. The client — ЕИК, history, Сметкоплан

The client's ЕИК is the key of everything: it is the `BULSTAT` line of every
import file, the folder of the client's profile and history, and clients are
never mixed.

- At the start find the ЕИК (the export, the file name, or ask) and run
  `clients.py show <ЕИК>`: the profile, the earlier import files and their
  accounts, the Сметкоплан, the earlier feedback. Reuse what is settled and say
  so in one line.
- A client with no Сметкоплан: ask once, as a yes/no question, whether the
  accountant can give it („Имате ли сметкоплана на клиента? С него проверявам
  сметките.“). Keep it with `clients.py chart <ЕИК> --file <file>`.
- Build with `--clients "<work>/scheti-clients"`: `build.py` checks the
  accounts against the Сметкоплан and the history, and records the file in
  the client's history.
- Never take another client's settings — unless the accountant names the
  client („като при …“).
- **Three things are never remembered**: they change in Счетоводство Плюс
  between imports, because the accountants also work by hand there. Ask for
  them every time, before the file:
  - the client's **last protocol number** (`build.py --last-protocol`) — the
    protocols must continue it with no gap or repeat;
  - the **partner numbers outside the EU** — from the current export of the
    report „Асоциирани ИН по ЗДДС към подсметки“ (`partners.py`,
    `general-truths.md` §4). Only the names are kept: which partner of the
    program a name in the client's files is;
  - the **codes of open партиди**, for a bank statement — from the current report
    „Състояние на всички партиди“ (the skill `banka`).
  None goes into the profile, a mapping or a note. A remembered one leaves a
  gap, a repeat, a partner booked on someone else's sub-account, or a payment
  that closes someone else's invoice.
- The clients folder (`scheti-clients/` in the working folder) is the
  plugin's memory: tell the accountant once to keep it and to work in the same
  folder.

## 7. When the accountant says something is wrong

A „не е така“, „грешно е“, a correction or a complaint is the most valuable
thing the plugin gets. Every time:

1. **Ask** — in one short message, only what is missing:
   - what exactly is wrong (which document, which field or account);
   - what the right treatment is;
   - why — the rule or the case;
   - whether it holds for this document, for this client or for all clients.
2. **Fix** what can be fixed now: the documents, the mapping or the profile;
   build again; show the changed part (the accounts table, the totals).
3. **Record** it: write the entry as JSON and run
   `python <skill-dir>/scripts/feedback.py add "<work>/feedback.json" --root "<work>/scheti-clients"`
   — fields `type` (грешка / предложение / добре), `skill`, `client` (ЕИК and
   name), `file`, `document`, `field`, `what`, `correct`, `reason`, `scope`
   (документ / клиент / всички), `done` (what you changed). Say it in one
   line: „Записах го като F-0007 — ще стигне до разработчика.“
4. A rule for this client goes into the profile notes too (with the
   accountant's agreement). A rule for all clients is the developer's to
   encode: record it with scope „всички“ and apply it now by hand.

Praise counts too: when the accountant says a result was right, record it as
„добре“ in one line. The `obratna-vrazka` skill gives the whole log to the
accountant to send to the developer.

## 8. The sub-agents

The plugin brings two sub-agents. Use them when the app offers them (the
Agent tool lists `scheti:conversion-reviewer` and `scheti:client-keeper`);
otherwise do their work yourself with the same scripts.

- **`scheti:conversion-reviewer`** — after `build.py`, before the hand-over.
  Give it the paths (the documents JSON, the `.txt`, the source, the
  `scheti-clients` folder, the scripts folder) and the decisions taken. It
  reads the file with fresh eyes against `unusual.md` and returns the
  questions to ask. It changes nothing.
- **`scheti:client-keeper`** — for the client's records: a long history to
  summarise, a Сметкоплан to import or to compare with the accounts used, the
  feedback recorded for the client. It returns a short brief.

Only you talk to the accountant: the sub-agents cannot ask questions. Turn
what they return into the questions of §2 and §4.
