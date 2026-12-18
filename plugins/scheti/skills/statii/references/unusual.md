# What is unusual — the checklist before a file is handed over

None of these is an error by itself, and the file is written as it is. Each is
a question for the accountant, who confirms it or corrects it
(`interaction.md` §4). The checklist grows with the office's feedback.

## Contents
1. What the script checks (insights.py)
2. What only Claude can see
3. How to report it

## 1. What the script checks (insights.py)

`build.py` runs these after every build and prints them under „Необичайно“;
`python <skill-dir>/scripts/insights.py <file>.txt [--clients <folder>]` runs
them on any import file. Each comes with a ready yes/no question.

| code | level | what | why it is unusual |
|------|-------|------|-------------------|
| U-01 | потвърдете | one account for Bulgarian and foreign partners (outside VAT, cash and bank accounts) | the groups are kept on separate accounts (`general-truths.md` §1); a file of Bulgarian partners with a few foreign ones on the same accounts is the typical slip |
| U-02 | потвърдете | an account of the other kind: an expense, supplier account or 4531 in sales; a revenue, customer account or 4532 in purchases | sales, purchases and протоколи never share a file (`general-truths.md` §8) |
| U-03 | потвърдете | the partner's number is the company's own ЕИК | a document of the other kind, or the wrong number |
| U-04 | потвърдете | a ledger column that does not fit the partner: к.20 / к.22 / к.25 to a Bulgarian partner; к.20 outside the EU; 20% or 9% VAT to an EU VAT number; tax credit on a foreign supplier's invoice | the columns follow the partner's group (`sales-diary.md`, `purchases-diary.md`) |
| U-05 | потвърдете | two sub-account types on one account (AN and AV …) | the types of one account are not mixed (`general-truths.md` §7) |
| U-06 | потвърдете | an invoice (вид 1) with a negative amount | probably a кредитно известие (вид 3) |
| U-07 | потвърдете | an account missing from the client's Сметкоплан | a typo, or an account the client does not have |
| U-08 | за сведение | an account the client has not used in this kind of file before | new for the client — worth a glance |
| U-09 | потвърдете | an operation code that is not in the program's „Счетоводни операции“ | the codes are the program's own list (`operation-codes.md`) — a typo, or a code the import will not know |
| U-10 | потвърдете | a document recorded in an earlier month than most of the file, with that month's declaration deadline | the record lands in the period of its date, which may be declared (`general-truths.md` §9); such a document has usually been sent and accounted for already — in a real month all five had been, and the office kept them out of the import |
| U-11 | потвърдете | an invoice or note whose number is not 10 digits: the company's own (sales), a Bulgarian supplier's (purchases) | Bulgarian invoices and notes carry a 10-digit number without letters (чл.114, ал.1, т.2 ЗДДС), and the number goes to НАП; an 11-digit number with a leading zero is the usual slip. Счетоводство Плюс refuses a Bulgarian partner's number that is not 10 digits, in the diary and outside it: in purchases `build.py` pads a shorter one with zeros and stops any other (an error; `strict_numbers` in `profile-format.md`) |
| U-12 | потвърдете | a purchase with and without tax credit in one document (к.9 and к.10–к.13) | how such a document is entered is not settled (`open-questions.md` §3); an office enters them by hand |
| U-13 | потвърдете | VAT that is not 0%, 9% or 20% of its base in a diary row (sales: к.11/к.12 at 20%, к.17/к.18 at 9%, к.13+к.14/к.15; purchases: к.10+к.12/к.11+к.13) | amounts that fit one rate mean one treatment for the whole document; amounts that fit none mean mixed treatments (a part without VAT, two rates) or a wrong amount (`general-truths.md` §10). From the source's rows the parts can be built; with totals only, an office enters the document by hand |
| U-14 | потвърдете | a partner whose number the program will not know it by: none (purchases), digits that are no valid Bulgarian number, another country's own number (EIN, a Chinese, Japanese, Hong Kong, UAE … number), the fifteen nines without a suffix | the program finds the partner's sub-account by the number and opens a new one for a number it does not know (`general-truths.md` §4). Nine digits, or no number, also make the engine take a foreign supplier for a Bulgarian one: the invoice gets a row in the дневник покупки. `partners.py` finds the numbers in the program's report |

U-07 and U-08 need the client in `scheti-clients/` (`clients.py`): the
Сметкоплан, and the earlier import files.

## 2. What only Claude can see

The script sees only the import file. Before the hand-over, also check what
you know from the source and the conversation:

- **The source mixes kinds**: issued and received invoices in one table;
  foreign invoices that need a протокол among ordinary purchases. Split them,
  one file per kind (`general-truths.md` §8).
- **The totals**: the file's ledger totals against the source's own totals
  (a totals row, the client's report). Every row left out is explained.
- **Rates**: 0% without a reason (ВОД, export, exempt) the source names. VAT
  that fits no rate (U-13): look at the source's rows — they may show the parts
  (`general-truths.md` §10).
- **Dates**: documents outside the tax period; an accounting date in another
  month; a document dated in the future; a document from a declared month —
  ask whether the client sent it before (`general-truths.md` §9).
- **Partners**: one number under two names, one name under two numbers
  (`lookup.py ids`); an EU partner without a valid VAT number in к.20 / к.22
  (`lookup.py vat`); a private person's ЕГН (`general-truths.md` §5).
- **Currency**: a partner in USD on the account of the euro partners
  (`general-truths.md` §2); a rate that is not БНБ's of the document's date.
- **Cash**: a large amount paid in cash (the limit is open — В-17).
- **The client's own rules**: a treatment that contradicts the profile notes,
  the earlier import files or the feedback recorded for the client
  (`clients.py show`).
- **Anything you had to guess.** A guess is never silent: it is a question.

## 3. How to report it

- One line each: what, which documents, why — then the yes/no question
  (`interaction.md` §2). More than five: the questionnaire workbook (§3 there).
- Say „Необичайно: нищо“ when nothing is — the accountant then knows it was
  checked.
- What the accountant confirms as right for the client goes into the profile
  notes (with agreement), so it is not asked again; what is wrong is
  corrected, built again, and recorded as feedback (`interaction.md` §7).
