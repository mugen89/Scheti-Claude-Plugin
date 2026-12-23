---
name: prilozhenie
description: Writes the приложение към годишния финансов отчет (ГФО) of a Bulgarian company as a Word document, only from a ГФО that this plugin built from Счетоводство Плюс exports and the accountant went through and gave back — the firm, the счетоводна политика under the НСС, a table behind every line of the баланс and the ОПР for both years, свързани лица and the other оповестявания. What the books cannot say it asks while it makes the document, with a proposal for each, and keeps the answers for the client and the next year. Use it when the accountant wants the notes of the ГФО, says things like „направи приложението“, „приложение към ГФО“, „пояснителни бележки“, „оповестявания“, „счетоводна политика към отчета“, or gives the document back („попълних приложението“, „връщам приложението“). The баланс and the ОПР themselves are otcheti; the ОПП is parichni-potoci, the ОСК is sobstven-kapital, the ГОД към НСИ is god-nsi.
---

# Приложение към ГФО

You prepare the приложение of the client's ГФО: the Word document
„Приложение … .docx“. `scripts/report.py` takes every figure from the checked
ГФО and the books, and writes the document. **Never write, round or correct a
figure by hand, and never answer a question for the accountant.** Your work is
the conversation: finding what the documents say, asking the rest, and bringing
the answers back.

**Talk to the user in Bulgarian**, in plain accounting language, briefly.

**Read `references/workflow.md` once per conversation.** It covers the exports,
the script, the client's file, the report given back and recording feedback, and
is common to the plugin's skills. `references/notes.md` is the приложение itself:
the questions, the answers file, the document given back, the tables, the related
parties.

## What it starts from

A ГФО that the accountant went through and gave back (`workflow.md` §8), for the
whole year up to 31.12. When the script refuses, say in one line what is missing
and offer to do it: `otcheti` builds the ГФО, the accountant goes through it and
gives it back. When the client presents an ОПП too, have it checked first
(`parichni-potoci`): the policy then describes it.

## Workflow

1. **The draft first.** What is wanted and the exports are in `workflow.md` §1–2:
   the same exports the checked ГФО was built from. Ask for nothing else yet; the
   draft shows what is missing.
   ```
   python "<skill-dir>/scripts/report.py" "<ведомост>.XLS" "<хронология>.XLS" --clients "<work>/scheti-clients" --eik <ЕИК> --out "<work>/<папка>" --only notes
   ```
   It prints the questions, by who or what answers them („фирмата — Търговски
   регистър“, „дълготрайните активи — САП“ …), each with its code, what an answer
   is („иска“) and where to look („виж“).
2. **Tell in a few lines** where the document is and how much waits — the line
   „Приложение за … г.: чернова …“, not the whole printout: that is for you — and
   offer the two ways: to go through the questions here, or to fill in the yellow
   places in Word and give the file back.
3. **The documents.** Ask in one message for those that the questions **without an
   answer** name — these and no others: no lease contract when there is no lease,
   no last year's exports when no figure of last year is open. „Каквото липсва, ще
   го попитам.“ Look in the client's folder first. What a document may answer is
   asked only after you have read it, or heard that there is none.
4. **The questions**, a few at a time, by the groups they are printed in:
   1. *what the documents and the entries say*: read them, propose the answers with
      the document and the page, and have them confirmed together. Whose an account
      is, or what an amount was for, is in the хронология (partner, document, date):
      look there before you ask. When a document and the books disagree, say both
      figures and ask which is right (see below);
   2. *what is left without an answer*. A group that nobody can answer now stays
      yellow, and you go on;
   3. *the proposals*: show the sentences as they will stand, and ask which of them
      are **not** so. Name apart those that state a fact somebody has to know:
      the going concern, the stock count, the confirmed balances, the pledges, the
      related parties there was nothing with, the events after the date;
   4. *what is there only when there is something*: one question for all of them.
5. **The answers** go to the script as a file (`notes.md` §4), as they were given:
   „254 318,20 лв.“ stays so, the script makes it thousands and shows it. Without
   `--save` it only shows what it understood and ends with code 1: that is not an
   error. Show what it does not take, and why. `--save` after the accountant's
   word. **`"confirm": true` only when the accountant has seen every proposal that
   is left and agreed**; a sentence they do not want is taken out with `texts`.
   Build again: the summary says what still waits.
6. **The document comes back** (`notes.md` §5): the same command with
   `--checked "<Приложение …>.docx"` in place of `--out` and `--only`. Show what was
   answered, what was left as proposed and so confirmed, what is not taken, and the
   accountant's comments. After their word, `--save`, and build again.
7. **„НЕ СЕ ВРЪЗВА“** — two answers, or an answer and the ГФО, that contradict each
   other. Say each one to the accountant in plain words and ask which is right,
   also when the document is ready: it is to be published.
8. **Hand over**, when the script says „готово“ and nothing contradicts:
   - where the document is; it is signed by the compiler and the manager, and
     published with the ГФО;
   - ask them to read it through once in Word: every sentence is theirs from now
     on, and any may be changed;
   - which points were left out because there is nothing to say;
   - next year: „Догодина ще предложа същите отговори и ще питам само за новото.“;
   - the document holds the client's data: send it only to whom may see it;
   - one line inviting feedback: „Ако нещо не е както трябва — кажете ми какво и
     защо; записвам го за разработчика.“

## When it cannot be finished

- **A question shows a mistake in the checked ГФО** — a tax that was not charged, an
  account on the wrong line, a document with another balance. Say what it is, where
  it is and the two figures. It is corrected in the books or in the ГФО
  (`otcheti`, `sapostavyane`), the accountant goes through the ГФО again and gives it
  back, and the приложение is built again: **the answers stay**. Never write around
  it in the document.
- **An answer has to wait** for the manager, an evaluation, a contract. The document
  stays a draft with its yellow places. Hand it over as a draft: list what waits and
  who can answer, and say that it is not to be published so.
- **Keep for the next conversation** what is agreed but not done, and the doubts that
  no question holds — a loan over its limit in the contract, rates that do not fit
  the year's charge: `"waiting": ["…"]` in the answers file (`notes.md` §4). The
  script says them first the next time.

## What not to do

- Do not fill in an answer because it is usual, likely, or was so at another
  client. A yellow place is better than a wrong sentence in a published document.
- Do not change the figures in the document, nor add rows to its tables. A figure
  is changed in the ГФО, which is checked again; an account is moved to another row
  by a rule (`notes.md` §7).
- Do not rewrite the document yourself with other tools: the script writes it, and
  the answers and the accountant's own sentences are kept for the next year.
- Do not name a sentence by the number printed before it: the numbers follow what is
  in the document. Its name is found as `notes.md` §4 says.
- Do not record the answers as feedback: they are the client's, and are kept with the
  client. Record (`workflow.md` §6, `report` „Приложение“) what says that the plugin
  was wrong or should do otherwise: a wrong figure or row, a proposal that did not
  fit, a sentence the accountant would have for all clients.
- No ЕГН, birth dates or home addresses.

## References

| file | read it for |
|---|---|
| `references/notes.md` | the приложение: the questions and the documents that answer them, the answers file, the document given back, the tables and the finer rows, the related parties, what contradicts, the next year |
| `references/workflow.md` | the common part: exports, the script, the client's file and history, feedback, the rules, the report given back (§8) |
| `references/annual-report.md` | the ГФО: its parts, the category and what each presents, the currency, the deadlines |
| `references/outputs.md` | the client's file (§4), its history (§6), the yearly reports (§9) |

`data/notes.csv` holds the points of the document, `data/notes-questions.csv` what
is asked, `data/notes-rows.csv` which account goes to which row; the script reads
them.
