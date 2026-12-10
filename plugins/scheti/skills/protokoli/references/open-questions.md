# Open questions — decisions that belong to the accountant

Known gaps. When a conversion touches one, say so to the user in plain words,
apply the default below, and record the accountant's answer in the client
profile's `notes` (with the date). Never present a default from this page as
settled law.

## 1. Foreign suppliers in дневник покупки — the criteria are not collected yet

The plugin, like the web application, writes a document from a supplier that is
not Bulgarian (by its ДДС №: not BG + 9/10/13 digits) as **header + statement
only** — gross amounts on the expense accounts, no 4531, no дневник-покупки row
(`settings.foreign_header_only: true`). The VAT side is expected to come from a
протокол за самоначисляване (the `protokoli` skill) or the customs document.

How accountants choose the дневник-покупки columns for suppliers outside
Bulgaria (ЕС vs. трети страни, стоки vs. услуги, ВОП, внос, чл.82, обратно
начисляване, документи без ДДС № …) is **being gathered** and is not encoded.
Until it is:

- keep the default and tell the user that the foreign documents carry no
  diary data in this file;
- if the accountant wants a foreign document in the diary, set
  `"bulgarian": true` on it (or `foreign_header_only: false`) **and** its
  treatment explicitly, after they confirm the column;
- write down every answer they give (which supplier / kind of supply → which
  treatment or column) in the profile's notes — these become the criteria.

## 2. Protocol grounds other than services

Only `services` (услуги от доставчик от ЕС, чл.82, ал.2, т.3) is confirmed by a
file Счетоводство Плюс accepted. `vop`, `install`, `gas-electricity`,
`163a-01/02` and `personal-use` use the engine's inferred columns; the build
warns on every such document. Ask the accountant to confirm the first import.

## 3. Mixed treatments in one purchase document

With `diary_rule: vba` (default) the rules are the licensed module's (VBA).
With `diary_rule: ai` a document mixing treatments becomes „различна основа“
(ДДС вид 3, STTV 9) — the AI lane's placeholder until confirmed samples exist.

## 4. Sales — a document with lines of different signs

An invoice that deducts an advance (positive and negative lines) is refused:
the converters write all amounts of a sale with one sign. Ask how the client
books it (a separate credit note, or a different statement).

## 5. Sales in a foreign currency

AI Accounting sales exports are in euro. The web application can add the
amount in the client's currency on 411 („Клиент във валута“), using the day's
exchange rate; the plugin has no rates — only a currency amount given in the
documents is written (`settings.receivable_currency_code`).

## 6. The ledger column labels

The к.N names the plugin shows follow the web application's diary definitions
(к.19 износ, к.20 ВОД, к.21 чл.140/146/173, к.22 услуги по чл.21/22, к.23
чл.69, к.24 освободени, к.25 тристранни). The positions are what Счетоводство
Плюс reads; if the accountant's form numbers them differently, trust the
position and ask.
