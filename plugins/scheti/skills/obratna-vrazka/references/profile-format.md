# Client profile (`scheti-profile/1`) and settings

What stays the same for a client from month to month: the company ЕИК, the
accounts, the folder, the operation codes chosen from the program's list
(`operation-codes.md`) and the diary text, the cash account, and the decisions
the accountant took. Kept in
the user's working folder:

```
scheti-clients/
  123456786/                      ← one folder per client ЕИК — clients never mix
    profile.json                  ← this file
    prihodi-ai.mapping.json       ← mappings for this client's sources (optional)
    razhodi-erp.mapping.json
    history.jsonl                 ← every import file build.py or bank.py wrote (clients.py)
    smetkoplan.json               ← the client's Сметкоплан, when given (clients.py chart)
    client.json                   ← the client's name, when no file gives it
    ibans.json                    ← whose the IBANs in its bank statements are (bank.py)
  _feedback/feedback.jsonl        ← the accountants' feedback (feedback.py)
  _rates/                         ← БНБ's tables already fetched (lookup.py --cache)
```

`clients.py list` shows every client in the folder, `clients.py show <ЕИК>`
one client: the profile, the import files made, the accounts they booked, the
Сметкоплан and the feedback. Keep the whole `scheti-clients` folder: it is the
plugin's memory of the office's clients.

`build.py` finds `scheti-clients/<ЕИК>/profile.json` by the ЕИК in the documents
file (next to that file or in the current folder, or up to 3 folders above).
Create the folder the first time a client is converted and the accountant has
confirmed the accounts; update it when a decision changes. Tell the user what
you saved — it is their configuration.

## Example

```json
{
  "format": "scheti-profile/1",
  "company": {"eik": "123456786", "name": "Примерна фирма ООД"},
  "sales": {
    "receivable": {"account": "411", "sub": "AN"},
    "folder": 1,
    "operation": {"code": "703", "name": "Счетоводни услуги"},
    "cash": {"account": "501", "operation_code": "501"},
    "accounting_date": "document"
  },
  "purchases": {
    "payable": {"account": "401", "marker": "PN"},
    "folder": 2,
    "cash": {"account": "501", "operation_code": "505"},
    "accounting_date": "tax_period"
  },
  "protocols": {
    "folder": 6,
    "version": "V2.0"
  },
  "partner_names": {
    "Alfa Pvt Ltd": "ALFA PRIVATE LIMITED"
  },
  "notes": [
    "2026-11-20 счетоводителят: услуги от ЕС без ДДС → к.22 (eu-services)",
    "2026-12-14 счетоводителят: текстът в дневника (к.8) — кратко описание на всеки документ",
    "Кредитните известия на Алфа ООД са с положителни суми в експорта"
  ]
}
```

`notes` is free text — record decisions and their date there, so the next
conversation does not ask again.

`partner_names`: a partner's name in the client's files → its name in the
program, where they differ. `partners.py apply --remember` writes it after the
accountant has confirmed them. Names only: the number comes from the program's
current report each time (`general-truths.md` §4).

The bank's settings are in a section `bank` — the 503… account and the папка
of every bank account, the account for sums without a document, the client's rules — which
`bank.py` writes; the skill `banka` describes it.

## Settings per kind

The file's `settings` override the profile; a document's own fields override both.

### sales

| setting | default | meaning |
|---------|---------|---------|
| `receivable` | `{"account": null, "sub": "AN"}` | Дт of the statement (411 клиенти). The sub is the подсметка code written after the account; „$“ is added for a text sub. |
| `vat_account` | `4532` | ДДС по продажби |
| `folder` | — | default папка |
| `operation` | — | default `{code, name}` when the lines give none: the code from the program's list, the name is the diary text (к.8 → НАП, `operation-codes.md`) |
| `cash` | — | `{"account": "501", "operation_code": "…"}` for documents paid in cash |
| `accounting_date` | `document` | `document` = the document date; `tax_period` = the 1st of the tax period's month (never before the document date — as the web app) |
| `quantities` | `false` | write the quantity next to each revenue account |
| `negative_doc_types` | `[3, 13, 23]` | document types written with negative amounts |
| `receivable_currency_code` | — | a client kept in currency: the receivable's sub becomes this code and the currency amount is written |

### purchases

| setting | default | meaning |
|---------|---------|---------|
| `payable` | `{"account": null, "marker": "PN"}` | Кт of the statement (401 доставчици) and its marker |
| `vat_account` | `4531` | ДДС по покупки |
| `folder`, `operation`, `cash`, `negative_doc_types` | as in sales | |
| `accounting_date` | `tax_period` | as in sales (the converters' purchases default) |
| `quantities` | `true` | quantities on the expense accounts |
| `foreign_header_only` | `true` | a foreign supplier → header row + statement only (gross, no 4531, no diary) |
| `strict_numbers` | `true` in `build.py` | a Bulgarian partner's document number — any partner whose number is digits, with or without BG; a customs document's MRN aside — must be exactly 10 digits: a shorter one gets leading zeros, letters, signs or more digits are an error. Счетоводство Плюс refuses them, in the diary and outside it („Неправилна дължина“, „Нецифров символ“ — the user, 14.12.2026; the QA, 18.12.2026). `false` writes the number as it is (the web application's behaviour) |
| `currency_marker` | — | e.g. `"PV"`: a document not in euro gets its currency amount on the payable under this code; quantities are then dropped… |
| `currency_with_quantities` | `false` | …unless this is `true` („Доставчик - количество (PV)“ in the web app) |
| `diary_rule` | `vba` | how a document's diary type is decided: `vba` = the licensed module („Покупки“), `ai` = the AI Accounting lane (`purchases-diary.md`) |
| `uppercase_names` | `true` | supplier names in capitals |
| `equalize` | `true` | spread rounding cents over the expense lines so the statement balances (never more than 5 cents in all) |

### protocols

| setting | default | meaning |
|---------|---------|---------|
| `version` | `V2.0` | file header; `V3.0` is needed for к.8а (чл.163а) and is chosen automatically then |
| `doc_type` | `9` | „Протокол или друг документ за ДДС разчет“ |
| `tax_debit` / `tax_credit` | `4531` / `4532` | the statement Дт 4531 / Кт 4532 |
| `no_credit_debit` | — | Дт account when there is no right to credit (e.g. the expense account); empty = 4531 |
| `folder` | — | default папка |
| `operation` | `{"code": "459", "name_sales": "Самоначислен ДДС", "name_purchases": "Самоначислен ДДС"}` | |
| `ground` | `services` | default основание |
| `credit` | — (the ground's default) | `full`, `partial`, `none`, `absent` |
| `vat_rate` | `20` | to compute the tax from the base |
| `comment_prefix` / `comment_with_invoice_date` | `"ф. "` / `false` | the STTV comment made from `invoice` |
| `different_base` | `true` | „различна основа“ T on both diary rows |
| `skip_bulgarian` | `true` | a supplier with a Bulgarian ДДС № gets no protocol (skipped, listed) |
| `numbering` | — | `{"by_date": false}` — the order of the numbers: file order, or by protocol date. The last number is never kept here: it is asked for every file and given to `build.py --last-protocol`; a `last_used` here is not used (`build.py` warns) |
| `earlier_date` | — | `{"before": "01.12.2026", "date": "30.11.2026"}` — a protocol dated before `before` gets `date`: the office's rule for an earlier month's invoices, with `numbering.by_date`. The dates are the month's: give them in the documents' `settings` for each file; `build.py` ignores them in the profile |
| `accounting_date` | — | one счетоводна дата for all (default: each protocol's date) |
