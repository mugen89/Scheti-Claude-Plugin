# Дневник продажби — what each column holds and how a line gets there

The дневник за продажбите (ППЗДДС, Приложение № 10) lists every tax document the
client **issues** — invoices, notes, отчети за продажбите — and the протоколи by
which it charges VAT to itself. Its totals are the output side of the
справка-декларация. In the plugin every sales line names its column with a
`category`; a протокол's columns come from its `ground` (`protocol-grounds.md`).
Both are VAT decisions: propose them from evidence, let the accountant confirm,
and record the client's rules in the profile notes. A wrong column imports
without complaint and surfaces only in the VAT return. What only an accountant
can settle is in `open-questions.md`.

## Contents
1. Choosing the column — start here
2. The columns
3. Notes by column
4. What Счетоводство Плюс records besides the amounts
5. Evidence for the choice
6. AI Accounting exports
7. Document codes and the customer's number
8. Periods, credit notes, corrections, euro
9. Signs
10. Checks
11. Worked examples
12. Sources

## 1. Choosing the column — start here

| situation | `category` | columns |
|-----------|------------|---------|
| domestic sale at 20%; also a distance sale whose place of supply is Bulgaria | `20` | к.11 base, к.12 VAT |
| domestic sale at the reduced 9% rate (чл.66 ЗДДС, e.g. hotel accommodation) | `9` | к.17, к.18 |
| 0% under глава трета: export outside the EU, goods transport to or from a country outside the EU, international passenger transport, and the services tied to them (чл.28–36а) | `0-export` | к.19 |
| goods dispatched to a customer registered for VAT in another EU state (ВОД) | `vod` | к.20 |
| 0% under чл.140, 146, 173: a package tour enjoyed outside the EU, margin-scheme goods exported, supplies under international agreements or to NATO forces and EU institutions | `0-art140` | к.21 |
| a service under the general B2B rule (чл.21, ал.2) to a business in **another EU state** | `eu-services` | к.22 |
| a supply whose place is outside Bulgaria and that would give credit if made here (чл.69, ал.2) — a service to a business **outside the EU**, work on property abroad, B2C services taxed abroad, distance and OSS sales taxed in another EU state | `art69` | к.23 |
| an exempt supply (чл.39–49), or a supply abroad that would be exempt here | `exempt` | к.24 |
| the client as intermediary in a triangular operation (чл.15) | `triangular` | к.25 |
| tax on goods or services used for personal needs | `tax-16` | к.16, tax only |
| booked, but not a ledger document | `none` | — |
| протокол for ВОП or a supply under чл.82, ал.2–6 | the `protokoli` skill | к.13 or к.14, and к.15 |
| протокол for import VAT deferred under чл.167а (Приложение № 3) | — not produced by the plugin | к.8а code 03, к.11, к.12 (ППЗДДС чл.49а) |
| credit or debit note | the original's category | the original's columns |

## 2. The columns

Headings as in ППЗДДС, Приложение № 10 (ДО = данъчна основа). „Return“ is the
справка-декларация cell; „Сч. Плюс“ is the Prod row's field.

| к. | heading | return | Сч. Плюс | `category` |
|----|---------|--------|----------|------------|
| 8а | Доставка по чл. 163а ЗДДС или внос по чл. 167а от ЗДДС — a code, empty for ordinary sales | — | к.8а (V3.0 only) | the document's `marker_8a` |
| 9 | Общ размер на ДО за облагане с ДДС | 01 | DO_All | computed |
| 10 | Всичко начислен ДДС | 20 | DDS_All | computed |
| 11 | ДО на облагаемите доставки със ставка 20 %, вкл. дистанционни продажби, с място на изпълнение на територията на страната | 11 | DO_20 | `20` |
| 12 | Начислен ДДС за доставки по к. 11 и начислен данък (20 %), предвиден в закона в други случаи | 21 | DDS_20 | `20` |
| 13 | ДО на ВОП | 12 | DO_VOP | `vop` (протокол) |
| 14 | ДО на получени доставки по чл. 82, ал. 2–6 ЗДДС | 12, with к.13 | DO_82 | `art82` (протокол) |
| 15 | Начислен ДДС за ВОП и доставки по к. 14 | 22 | DDS_VOP | `vop`, `art82` |
| 16 | Начислен данък за доставки на стоки и услуги за лични нужди | 23 | DDS_Drug | `tax-16` |
| 17 | ДО на облагаемите доставки със ставка 9 % | 13 | DO_7 | `9` |
| 18 | Начислен ДДС за доставките по к. 17 | 24 | DDS_7 | `9` |
| 19 | ДО на доставките със ставка 0 % по глава трета от ЗДДС | 14 | DO_0 | `0-export` |
| 20 | ДО на ВОД | 15 | DO_0VOD | `vod` |
| 21 | ДО на доставки по чл. 140, 146, чл. 173 ЗДДС | 16 | DO_140 | `0-art140` |
| 22 | ДО на доставки на услуги по чл. 21, ал. 2 ЗДДС с място на изпълнение на територията на друга държава членка | 17 | DO_22_24 | `eu-services` |
| 23 | ДО на доставки по чл. 69, ал. 2 ЗДДС, вкл. ДО на доставките при условията на дистанционни продажби с място на изпълнение на територията на друга държава членка | 18 | DO_69 | `art69` |
| 24 | ДО на освободени доставки и освободените ВОП | 19 | DO_0VOP | `exempt` |
| 25 | ДО на доставки като посредник в тристранни операции | 18, with к.23 | DO_3D | `triangular` |

The engine writes к.9 = 11 + 13 + 14 + 17 + 19 + 20 + 21 and к.10 = 12 + 15 + 16
+ 18. Columns 22 to 25 are outside к.9.

к.8а codes: 01 and 02 for чл.163а (Приложение № 2, parts I and II), 03 for
deferred import VAT (Приложение № 3); the 4x codes belong to the call-off stock
register.

Счетоводство Плюс's field names keep older wording: DO_7 / DDS_7 for the 9%
columns, DO_22_24 from when к.22 cited чл.21, ал.3 and чл.22–24, and DDS_Drug
from when к.16 was „данък в други случаи“. The program reads positions, so the
names do not matter.

## 3. Notes by column

- **к.11 and к.12**: ordinary 20% sales. к.12 also takes 20% tax that the law
  charges in other cases, with no base in к.11. So on such a document к.12 need
  not be 20% of к.11.
- **к.13 to к.15**: tax the client charges itself with a протокол по чл.117.
  - ВОП goes in к.13.
  - к.14 takes the supplies under чл.82, ал.2–6: services from a supplier not
    established in Bulgaria; gas, electricity, heating and cooling through
    networks; the final acquirer in a triangular operation; investment gold;
    чл.163а (with the к.8а code); goods for the continental shelf.
  - к.15 holds the tax on both.
  - The same протокол goes into the purchases ledger.
- **к.16**: tax only, with no base column. It holds the tax on goods and
  services used for personal needs under чл.6, ал.3, т.1 and чл.9, ал.3, т.1–2
  (ППЗДДС чл.113а), documented with a протокол, code 09.
  - Other deemed supplies keep their base and tax in к.11 / к.12, for example
    free transfers to third parties such as gifts and advertising samples
    (чл.6, ал.3, т.2).
  - Keep a `tax-16` line's base at 0. The engine, like the web application,
    counts that base into к.9.
  - The `protokoli` skill's `personal-use` ground writes к.11 / к.12 today; see
    `open-questions.md`.
- **к.17 and к.18**: the reduced 9% rate.
- **к.19**: глава трета ЗДДС, only when the place of supply is Bulgaria:
  - export (чл.28);
  - international passenger transport (чл.29);
  - goods transport to or from a country outside the EU, with the forwarding,
    courier and postal services tied to it (чл.30). Transport between two EU
    states is not here. It follows the general rules: к.11 for a Bulgarian
    business customer, к.22 for a business in another EU state;
  - supplies for international transport: ships, aircraft, airport and
    navigation services (чл.31);
  - international goods traffic (чл.32);
  - processing for export (чл.33);
  - gold for central banks (чл.34);
  - duty-free shops (чл.35);
  - supplies to an electronic interface (чл.35а);
  - intermediaries in these supplies (чл.36);
  - services tied to imports (чл.36а).

  ВОД is not here — it has к.20. Since July 2022 глава трета is titled
  „Освобождаване с право на приспадане на данъчен кредит“, so an invoice may
  call these supplies „освободени“: they are still к.19, not к.24.
- **к.20**: goods dispatched to a customer registered for VAT in another member
  state. Also reported in VIES.
- **к.21**: only these three articles.
  - чл.140: a package tour whose services are enjoyed outside the EU.
  - чл.146: margin-scheme goods exported.
  - чл.173: supplies exempt under international agreements, and supplies to
    NATO forces and headquarters, EU institutions, diplomatic missions and
    international organisations.

  **International transport is not in к.21.**
- **к.22**: only services under the general B2B rule (чл.21, ал.2) to a business
  in another EU state, which charges the VAT itself. Also reported in VIES. A
  service under the same rule to a business **outside** the EU is к.23.
- **к.23**: supplies whose place is outside Bulgaria and that would give credit
  if made here (чл.69, ал.2):
  - services to businesses outside the EU;
  - services tied to property abroad, even for an EU business (НАП opinion);
  - B2C services taxed abroad;
  - financial and insurance services to recipients outside the EU;
  - distance sales taxed in another EU state.

  **OSS sales** (съюзна схема) are one line per sales report (code 81) in
  columns 1–5 and к.23. The invoices for those supplies are not entered
  (ППЗДДС чл.113, ал.19, since 26.07.2022), and nothing goes into VIES. A
  supply abroad that would be exempt here goes to к.24.
- **к.24**: exempt supplies (чл.39–49: financial, insurance, health, education,
  residential rent, land and others) and exempt ВОП.
- **к.25**: the client as the intermediary in a triangular operation (чл.15).
  - The invoice cites „чл. 141 от Директива 2006/112/ЕО“.
  - Also reported in VIES.
  - Its purchase from the first supplier goes into the purchases ledger's к.15
    (`purchases-diary.md`).

## 4. What Счетоводство Плюс records besides the amounts

- **ДДС вид** on the Prod row: 0 облагаеми, 1 освободени, 2 ВОД, 3 износ,
  4 ВОП, 5 туризъм (the program's name for the 9% hotel rate), 6 други.
- **Вид статия** (the STTV row): 0 обикновена, 5 протокол с ДДС, 7 ВОП, 8 ВОД,
  10 „с дневник продажби“. The program has more (1 преоценка, 2 служебен приход,
  3 служебна валутна разлика, 4 приключване на ДДС, 6 анулиране на документ,
  9 с дневник покупки, 11 отложен данъчен кредит); the converters do not write
  them.
- **Различна основа** (T): the diary amounts are not what the statement books —
  протоколи and чл.163а documents.

The engine sets them from the categories:

| `category` | ДДС вид | вид статия |
|------------|---------|------------|
| `20` | 0 | 0 |
| `9` | 5 | 0 |
| `0-export` | 3 | 10 |
| `vod` | 2 | 8 |
| `0-art140`, `eu-services`, `art69`, `triangular` | 6 | 10 |
| `exempt` | 1 | 0 |
| `vop`, `art82` | 4 | 7 |
| `tax-16` | 4 | 10 |
| several categories in one document | 6 | 10 |

## 5. Evidence for the choice

- **The rate** (VAT ÷ base): 20% → `20`, 9% → `9`. 0% is the hard case.
- **The customer's ДДС №**:
  - An EU prefix (DE, RO, IT, and EL for Greece) points to `vod` for goods or
    `eu-services` for services.
  - A foreign customer with no EU VAT number points to `0-export` (goods leaving
    the EU) or `art69` (services, supplies abroad).
- **Goods or services**: the revenue account (701/702 goods, 703 services), the
  export's „Вид“ column (Стока / Услуга), the article text.
- **Text on the invoice**:

  | text | category |
  |------|----------|
  | „чл.53“, „ВОД“ | `vod` |
  | „чл.21, ал.2“, „обратно начисляване“, „reverse charge“, „Art. 196“ | `eu-services` when the customer is in the EU; `art69` when it is not |
  | „чл.28“, „износ“, „чл.29“–„чл.31“, „международен транспорт“ to or from outside the EU | `0-export` |
  | „чл.140“, „чл.146“, „чл.173“ | `0-art140` |
  | „чл.69, ал.2“ | `art69` |
  | „чл.39“–„чл.49“, „освободена доставка“ | `exempt` |
  | „чл. 141 от Директива 2006/112/ЕО“, „тристранна операция“ | `triangular` |
- **The source's own diary column**: AI Accounting exports (§6).

When the evidence is thin — 0% with no text and no VAT number — ask, giving your
best guess and why: „0% към Gamma GmbH (DE123456789), сметка 703: това услуга по
чл.21, ал.2 ли е (к.22)?“. A rule the accountant states for a client („всички 0%
на този клиент са ВОД“) goes into the profile notes and into the client's
mapping (`map` on the rate or the country).

## 6. AI Accounting exports

The export carries the decision in columns AB–AK, and the reader applies it as
the web application does:

| column | category |
|--------|----------|
| AB/AC | `20` |
| AD/AE | `9` |
| AF | `vod` |
| AG | `0-export` |
| AH | `0-art140` |
| AI | `eu-services` |
| AJ | `art69` |
| AK | `exempt` |

A line with none of them gets `none`.

Column AH is labelled „международен транспорт 0% (чл.140/146/173)“ and goes to
к.21. By the law, international transport belongs in к.19 (§3). When
`convert.py` reports amounts under `0-art140` for an export, tell the user and
point to `open-questions.md`, item 7. In a documents JSON you write yourself,
international transport is `0-export`: there is no `transport` category.

## 7. Document codes and the customer's number

Codes allowed in the sales ledger (ППЗДДС, Приложение № 12):

- 01 фактура, 02 дебитно известие, 03 кредитно известие;
- 04 регистър на стоки, изпратени при складиране до поискване (чл.15а);
- 07 митнически документ, 09 протокол или друг документ;
- 11–13 the same three under касова отчетност;
- 23 кредитно известие по чл.126б, ал.1, 29 протокол по чл.126б, ал.2 и 7;
- 81 отчет за продажбите, 82 отчет при специален ред на облагане;
- 91, 93, 94 протоколи по чл.151в; 95 протокол за безвъзмездно предоставени
  храни.

50 and 83–85 were temporary measures that ended on 31.12.2023. 05 and 92 are not
allowed. Codes 04, 11, 12 and 13 are entered but do **not** count in the
return's totals. The plugin's `doc_type` is the same number (`accounts.md`).

**The customer's identifier** (column 6):

- its ДДС № when it is registered for VAT, in Bulgaria or in another member
  state, with the country prefix;
- otherwise its identifier under § 1 of the ППЗДДС: ЕИК / БУЛСТАТ, or НАП's
  service number for individuals;
- `999999999999999` (fifteen nines) for a foreign person with no Bulgarian
  registration and no EU VAT number, and for a non-taxable individual when the
  invoice need not show their number.

к.20, к.22 and к.25 also go into VIES, so they need the customer's EU VAT
number with its prefix. A ВОД needs a customer registered for VAT in another
member state who gave the supplier its number (ЗДДС чл.7, ал.1).
`scripts/lookup.py vat` checks the numbers in VIES (`online-checks.md` §4).

## 8. Periods, credit notes, corrections, euro

| case | rule |
|------|------|
| invoices, notes, протоколи, sales reports | the period of issue |
| ВОД | the period the tax becomes chargeable: the 15th of the month after the month of the supply, or the invoice date if the invoice is earlier — but an invoice for an advance received before the supply does not bring it forward (ЗДДС чл.51) |
| issued credit notes | the period of issue, negative, in the original's columns |
| an error found before the 14th | correct and resubmit the return and the ledgers |
| a document left out, found after the deadline | entered in the period it is found |
| a document entered wrongly, found after the deadline | НАП is notified in writing |
| a document cancelled in its own period | amounts empty or zero |
| a document cancelled in a later period | entered again with the opposite sign |

The 12-period window for the credit right is for purchases only. Ledgers are
filed by the 14th of the following month, and an empty period still gets an
empty ledger. From 1 July 2028 the ledgers are replaced by a return НАП
pre-fills from structured e-invoices (ДВ бр. 110/2026); the June 2028 period is
the last filed the current way.

**Euro.** From 1 January 2026 the ledgers and invoices are in euro.

- A document in leva entered in a 2026 period is converted: the base and the
  VAT each, ÷ 1.95583, rounded to the cent. This follows НАП and Ministry of
  Finance opinions under ЗВЕРБ, чл.12–13.
- Returns and corrections for periods up to 31 December 2025 stay in leva.
- Notes issued after 1 January 2026 are in euro, also for an invoice in leva.

The plugin does not convert. Give it euro amounts, and ask when a source holds
leva.

## 9. Signs

Credit notes are written negative in the statement and the diary: types 3, 13
and 23 by default; the AI Accounting reader treats only type 3 as negative, as
the web application does. Debit notes and invoices are written positive. Lines
of one document must share a sign.

## 10. Checks

The engine refuses VAT on a line whose column has no tax (any 0% column) and a
document whose lines have different signs. It warns when the VAT is not 20% or
9% of the base. Check these yourself, and tell the user:

- к.20, к.22 and к.25 documents carry the customer's EU VAT number with its
  prefix;
- every 0% line has a category chosen from evidence, not from the rate alone;
- a ВОД invoice is in the period its tax became chargeable;
- every протокол is in both ledgers (the `protokoli` skill writes it so);
- the document code is one the sales ledger accepts (§7);
- euro amounts for 2026 periods.

## 11. Worked examples

From balans.bg, in leva and mostly from 2019. Use them for the column logic, not
for current rates or thresholds. к.9 and к.10 are worked out with the formulas in
§2.

| example | columns | к.9 | к.10 |
|---------|---------|-----|------|
| sale of spirits at 20% | 11 = 34 000; 12 = 6 800 | 34 000 | 6 800 |
| online sale, sales report (code 81) | 11 = 40; 12 = 8 | 40 | 8 |
| travel services under the margin scheme, the month's protocol (the invoices carry no amounts) | 11 = 2 000; 12 = 400 | 2 000 | 400 |
| ВОП of televisions (протокол) | 13 = 400 000; 15 = 80 000 | 400 000 | 80 000 |
| natural gas from a foreign supplier (протокол) | 14 = 1 000 000; 15 = 200 000 | 1 000 000 | 200 000 |
| a monitor taken for personal use (протокол) | 16 = 960 | 0 | 960 |
| supply tied to international transport | 19 = 170 000 | 170 000 | 0 |
| ВОД of televisions | 20 = 400 000 | 400 000 | 0 |
| service to an EU company | 22 = 10 000 | 0 | 0 |
| distance sale to another EU state | 23 = 12 000 | 0 | 0 |
| sale of company shares (exempt) | 24 = 50 000 | 0 | 0 |
| triangular operation, the intermediary | 25 = 40 000 | 0 | 0 |

## 12. Sources

- ППЗДДС, Приложения № 10 and 12 (the ledger, the file structure, the codes,
  column 6); чл.113, ал.12 and 19, чл.113а, чл.49а, чл.97а:
  https://lex.bg/laws/ldoc/2135534826 — last amended ДВ бр. 54/2024; the ledger
  annexes unchanged since 2020 and 2023.
- ЗДДС — глава трета (чл.28–37), чл.21, 51, 66, 69, 82, 140, 146, 173:
  https://lex.bg/laws/ldoc/2135533201
- ЗВЕРБ (the euro), чл.12–13 and 50–51; НАП's euro questions and answers.
- НАП, Наръчник по ДДС 2025 (as republished on kik-info.com), and НАП opinions
  on services for property abroad and transport to third countries.
- balans.bg — Сборник „Документиране и отчитане“ and its worked examples:
  https://balans.bg/sbornik/statiya/25052
