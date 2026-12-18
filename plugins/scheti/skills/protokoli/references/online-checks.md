# Online checks — partner numbers and exchange rates

Where the plugin checks a partner's number and takes an exchange rate, how to
ask, and what an answer proves. `scripts/lookup.py` does the asking. The call
structures below are for a reader without the script, and for reading its
output.

A check is evidence for the accountant, never a decision. Report what came back.
Do not change a document because of it without the accountant's word.

## Start here

| question | source | command |
|----------|--------|---------|
| Is the number well-formed (format, check digit, kind)? | offline | `lookup.py ids` |
| Is an EU or Bulgarian VAT number valid now, and whose is it? | VIES, the European Commission | `lookup.py vat` |
| Does a Bulgarian company exist, is it active, since when is it VAT-registered? | finansi.bg, papagal.bg — for a person to open | links in `lookup.py vat` |
| A currency's rate on a day; an amount in euro | БНБ's tables (the ECB's reference rates), read from kik-info.com and checked with the ECB | `lookup.py rate` |

## Contents
1. Rules
2. The script
3. Numbers offline
4. VIES
5. Bulgarian companies — finansi.bg and papagal.bg
6. Exchange rates — БНБ's tables, checked with the ECB
7. What to tell and keep

## 1. Rules

- **Send only the number or the day.** Never a client's name, an amount or a
  file.
- **Personal numbers stay on the computer.**
  - A bare 10-digit number (ЕГН or ЛНЧ) is never sent.
  - A person's VAT number (`BG` + 10 digits) goes to VIES only.
  - The script enforces both. Without the script, keep to them yourself.
- **One request at a time, about a second apart.** VIES answers bursts with
  `MS_MAX_CONCURRENT_REQ`; kik-info.com's terms forbid flooding it. Never split
  a list between parallel sub-agents: give one `lookup.py` call the whole list.
- **No automated access to finansi.bg or papagal.bg** (§5). Give the
  accountant the link.
- **An answer holds at the moment of the check.** VIES says whether a number is
  valid now, not on the invoice date. Keep the time of the check (§7).
- **No network, or a service down**: say so and give the links. Never guess a
  validity or a rate.
- **The script cannot connect** — the Claude app's code environment (or the
  office's network) may allow only some sites. The script's message names the
  site and the ones to allow: kik-info.com, data-api.ecb.europa.eu (rates),
  ec.europa.eu (VIES). Tell the user, once, who can allow them (the app's
  network settings for code, or the office's IT). Meanwhile:
  - With a web tool that opens a URL, open the same calls yourself: the VIES
    `GET` (§4), kik-info.com's page of the day and the ECB's CSV (§6). Keep the
    same rules — one at a time, no personal numbers, never finansi.bg or
    papagal.bg. Take the table's date from the page's title, copy a rate digit
    for digit, compare it with the ECB's, and give the user the URLs you read.
  - Without one, give the user the links; VIES has a page for people:
    `https://ec.europa.eu/taxation_customs/vies/`.

## 2. The script

```
python "<skill-dir>/scripts/lookup.py" ids <number>… | --documents <file>.documents.json
python "<skill-dir>/scripts/lookup.py" vat <number>… | --documents <file> [--requester BG…] [--max 100]
python "<skill-dir>/scripts/lookup.py" rate USD 07.12.2026 05.12.2026:1250.00 [--from-eur] [--cache <folder>] [--source ecb]
```

- `--documents` takes every partner of a documents file: the counterparty of
  sales and purchases, the supplier of protocols. One line per partner, with its
  name and its number of documents.
- `--json` prints one JSON document for a sub-agent to read.
- `rate`: a day may carry `:amount`. The amount is in the currency and comes
  back in euro; with `--from-eur` it goes the other way.
- `--cache <folder>` keeps the tables read from kik-info.com, and which table
  each past day got (`rate-tables.json`). A month's days are then asked once
  across runs. Use `scheti-clients/_rates` in the working folder: rates are
  public, not client data. A `bnb-tables.json` there is from version 0.2.0 and
  is no longer read.
- `--source ecb` takes the ECB's own rates instead (§6) — only when the
  accountant asks.
- `--requester` is the client's own VAT number. VIES then returns a consultation
  number (§4). Not tried yet with a real requester.
- Exit code 0: every number or day got an answer. 1: some got none (network, a
  service down, no rate). 2: a usage error.

## 3. Numbers offline (`ids`)

| the number | kind | sent to VIES |
|------------|------|--------------|
| `BG` + 9 digits, or 9 digits | ДДС № / ЕИК — check digit | yes, as BG + ЕИК |
| 13 digits | БУЛСТАТ of a branch — two check digits | the company's first 9 |
| 10 digits | ЕГН or ЛНЧ — a person's number | never |
| `BG` + 10 digits | VAT number of a natural person | VIES only |
| 15 nines + a suffix | substitute number (`general-truths.md` §4) | never |
| an EU prefix | the country's format (`general-truths.md` §6) | yes |
| `GR…` | flagged: Greece is `EL` | yes, as EL |
| ending in `-EX` | EU small-enterprise scheme number, not a VAT number | never |
| `NO`, `CHE`, `GB`, `EU…`, others | outside the EU | never |
| `12-3456789`; 18 characters; 15 digits starting 100; `12345678-000`; 13 digits with a Japanese check digit … | another country's own number (USA, China, the Emirates, Hong Kong, Japan …), told by its form: the program has the partner under another one (`partners.py`) | never |
| digits without `BG` that are no valid ЕИК, БУЛСТАТ, ЕГН or ЛНЧ | unknown: a mistake, or a partner abroad | never |

Check digits, for checking without the script:

- **ЕИК, 9 digits**: the first 8 digits × 1…8, sum mod 11. If that is 10, ×
  3…10, mod 11. If 10 again, the digit is 0.
- **БУЛСТАТ, 13 digits**: the first 9 must be a valid ЕИК. Then digits 9–12 ×
  2, 7, 3, 5, mod 11. If 10: × 4, 9, 5, 7, mod 11. If 10 again: 0.
- **ЕГН**: the first 9 digits × 2, 4, 8, 5, 10, 9, 7, 3, 6, mod 11; 10 → 0.
- **ЛНЧ**: × 21, 19, 17, 13, 11, 9, 7, 3, 1, mod 10.

A wrong check digit after `BG` means the number is mistyped. VIES would answer
„invalid“ too, so the script does not ask it. Without `BG` the number may also be
a foreign partner's own: nine digits are a ЕИК here and a tax number in Serbia.

The `-EX` number (ЗДДС чл.168ж, ал.11; чл.114, ал.13–14, since 2026): a
business in the EU small-enterprise scheme writes it on its invoices and
charges no VAT. How such an invoice is recorded is open (`open-questions.md`,
item 2).

With `--documents` the script also reports two kinds of irregular partner
(`general-truths.md` §4, Check):

- one number under several names;
- one name under several numbers, e.g. with and without `BG`.

## 4. VIES

The European Commission's VAT Information Exchange System asks the member
state's VAT register.

- **„Valid“**: the number is registered for VAT, for trade within the EU, now.
  In Bulgaria the VAT number is `BG` + the ЕИК (ЗДДС чл.94, ал.2), so for a
  Bulgarian company „valid“ means registered under ЗДДС.
- **What it does not tell**:
  - whether the number was valid on the invoice date;
  - why a number is invalid: never registered, deregistered, or mistyped.

  For a Bulgarian number with a right check digit, §5 tells which.
- **Name and address** come from the member state, as it keeps them: Cyrillic
  for Bulgaria, Greek for Greece. Some states give none (Germany): the answer
  has `---`, and the script prints that the state does not give a name.

The REST service (`https://ec.europa.eu/taxation_customs/vies/rest-api`, free,
no key):

| call | send | answer |
|------|------|--------|
| `POST /check-vat-number` (what the script uses) | JSON `{"countryCode": "BG", "vatNumber": "123456789"}` — the prefix apart; optionally `requesterMemberStateCode` + `requesterNumber` (the client's own VAT number) | `valid`, `name`, `address`, `requestDate` (UTC), `requestIdentifier` — the consultation number, only with a requester |
| `GET /ms/{CC}/vat/{number}` | `/ms/BG/vat/123456789` | the same in other words: `isValid`, `userError` (`VALID`, `INVALID` or an error code), `name`, `address`, `requestDate`, `requestIdentifier` |
| `GET /check-status` | — | `countries`: `availability` per state (`Available`, `Unavailable`, `Monitoring Disabled`) |
| `POST /check-vat-test-service` | test numbers | `100` valid, `200` invalid, `201`… one error code each (below) |

- An error comes back as `{"actionSucceed": false, "errorWrappers": [{"error":
  "CODE"}]}` (POST, often with HTTP 200), or in `userError` (GET).
- The published contract (`swagger_publicVAT.yaml`) has the POST calls and
  `check-status`. The GET is not in it, though it answered the same on
  2026-12-11. It is the easy form for a web-fetch tool.

| code (test number) | meaning | do |
|--------------------|---------|----|
| `INVALID_INPUT` (201) | wrong country or form — `GR` instead of `EL` | fix the input |
| `INVALID_REQUESTER_INFO` (202) | the requester's number is not accepted | check `--requester` |
| `SERVICE_UNAVAILABLE` (300), `MS_UNAVAILABLE` (301), `TIMEOUT` (302) | VIES or the state's system is down | try later |
| `GLOBAL_MAX_CONCURRENT_REQ(_TIME)` (500, 501), `MS_MAX_CONCURRENT_REQ(_TIME)` (600, 601) | too many requests at once | slow down, try later |
| `VAT_BLOCKED` (400), `IP_BLOCKED` (401) | VIES refuses | stop asking |

The script retries the „try later“ codes twice, after 3 and 10 seconds. After a
„stop“ code it sends nothing more.

How to read an answer for the accountant:

| answer | partner | what it means |
|--------|---------|---------------|
| valid | any | compare VIES's name with the documents' name; a different company is irregular |
| invalid | Bulgarian, right check digit | not registered under ЗДДС, or deregistered. A supplier charging VAT then gives no tax credit (ЗДДС чл.69, ал.1, т.1). Tell the accountant; open §5 |
| invalid | EU customer in к.20 (ВОД), к.22, к.25 | ВОД needs a customer registered for VAT in another state who gave its number (ЗДДС чл.7, ал.1). Irregular — tell the accountant |
| invalid | EU supplier (protocol) | tell the accountant; the protocol itself does not depend on it |
| no answer | any | not checked — say so, never „valid“ |

## 5. Bulgarian companies — finansi.bg and papagal.bg

Use them when:

- VIES says „invalid“ for a Bulgarian number with a right check digit;
- the name in the documents differs from the registered one;
- the accountant asks since when a company is VAT-registered.

These are **for a person, not for the plugin**:

- finansi.bg's terms forbid crawling, scraping and bots, and the site blocks
  them;
- papagal.bg refuses automated clients (HTTP 403).

Do not fetch them with a web tool either. `lookup.py vat` prints the links;
give them to the accountant and read only what the accountant reports or
pastes.

- **finansi.bg**: `https://finansi.bg/eik/<ЕИК>` (9 digits) opens the company. An
  unknown ЕИК gives „Страницата не е намерена“. The page shows:
  - the name with its legal form;
  - „статус: действащ“ or another status;
  - „ЕИК, град“, „основана“;
  - **„регистрация по ДДС: ДА - от <дата> г.“** or НЕ;
  - КИД 2008;
  - „състояние в регистъра към <дата>“ and „последна вписана промяна“.
- **papagal.bg**: a company's page is `https://papagal.bg/eik/<ЕИК>/<4
  characters>`. The ending is the site's own, so open papagal.bg and search by
  the ЕИК. The page shows **„Регистрация по ЗДДС: Да - BG<ЕИК> от <дата> на
  основание <член>“** (чл.96 is mandatory, чл.100 voluntary) or „Не“.
- **The official register** of companies is the Търговски регистър of the
  Агенция по вписванията (`portal.registryagency.bg`), also for a person to
  open. It does not hold VAT registration.

The pages also name managers and owners. Never copy them into notes or logs.

## 6. Exchange rates — БНБ's tables, checked with the ECB

**The law.** From 1 January 2026, ЗДДС чл.26, ал.6: a tax base in a foreign
currency is converted at the last exchange rate the European Central Bank
published at the moment the tax becomes chargeable. Between two non-euro
currencies, each currency's rate to the euro is used.

**БНБ publishes those rates.** Every Bulgarian working day, around 17:00
Bulgarian time, БНБ publishes the ECB's reference rates as its table. The
numbers are the same: all 234 days of 2026 that both have are identical.

**Where the script reads them.** bnb.bg's protection refuses automated
requests, so the script reads БНБ's tables from **kik-info.com**, a Bulgarian
reference site that republishes them. Every rate it uses is then checked
against the ECB's own (one request per run). A rate that differs is refused,
not used. On 2026-12-14, on all 13 table days compared, the 29 currencies on
kik-info.com equalled the ECB's.

**The rule the plugin uses** — the office's web application's, and so the
office's choice: a document takes the БНБ table in force on its date. That is
the day's own table, or else the closest earlier one, up to 14 days back:

- a weekend: Friday's;
- a Bulgarian holiday: the working day's before — **the office's rule**
  (decided 2026-12-11): on a holiday the last rate published is used. The
  script also tells the ECB's own rate of that day, in a note;
- today before about 17:00: yesterday's — the script says so; check again
  after 17:00;
- a day in the future: refused (kik-info.com would show the last table).

**Converting.** A rate is units of the currency for one euro (USD 1.0855).

- Currency → euro: amount **÷** rate, to the cent, half away from zero. This
  is how AI Accounting converts; it was checked to the cent on real exports.
- Euro → currency: amount × rate.
- Never multiply by the reverse rate (kik-info.com's „Обратен курс“, БНБ's
  „Евро за единица чуждестранна валута“): it is rounded. 10 000 USD ÷ 1.0855 =
  9 212.34 €, but × 0.9212 = 9 212.00 €.
- Leva: the fixed 1.95583, no table. Base and VAT each converted, to the cent
  (`open-questions.md`, item 10).

**Before 2026** БНБ's tables are in leva: leva for 1, 10, 100 or 1000 units.
The script gives the amount in leva, and the rate per euro through 1.95583.
These are БНБ's own rates: the ECB cannot check them.

**Where БНБ and the ECB part.**

- On a Bulgarian holiday (2026: 02.01, 03.03, 10.04, 13.04, 06.05, 25.05,
  07.09, 22.09…) the ECB fixes a rate and БНБ publishes none. The plugin takes
  the day before, and its note gives the ECB's rate of the day.
- On the ECB's own holidays (01.01, and Good Friday and Easter Monday of the
  Western Easter: 03.04 and 06.04 in 2026) БНБ repeats the last ECB rate. The
  check finds it equal.

The office decided (2026-12-11): on a day without a БНБ table, the last
published table — not the ECB's rate of that day. Which date's rate applies
when the document date and the tax event differ is still open
(`open-questions.md`, item 13).

**A whole table.** `lookup.py convert --table <file> --amount-col F --date-col C
--currency-col E [--to EUR] --excel <out>.xlsx` converts every row with an
amount (any currency into any other, through the euro, rounded once) and
writes the client's table back with the rate, the table date and the new
amount beside each row. Single amounts: `lookup.py convert USD:1250.00:07.12.2026
--to GBP`. Into leva before 2026: БНБ's own leva rate.

**kik-info.com's page** (`https://kik-info.com/spravochnik/currency-rates.php?date=07.12.2026`):

- One page per day, UTF-8, no key. It shows the table in force on that day:
  the day's own, or else the last one before it — on a weekend, a holiday,
  today before БНБ's table, and on a future day too.
- **The title names the table's date**: „Валутни курсове за 04.12.2026“ on the
  page of 06.12.2026. The script takes the date from there, never from the day
  asked.
- One table. Columns: „Валута“ (a flag and the name), „КОД“, the rate —
  „Евро (EUR)“, units of the currency for one euro, since 2026; „Лева (BGN)“,
  leva for the units, before — then „Обратен курс“, „За единици валута“,
  „Разлика“.
- Not rates: the euro's own row in the leva tables, and a currency listed with
  zeros (the ruble since 2022).
- The script refuses a page it does not fully understand: no date in the
  title, other columns, an unreadable number, rates the wrong way round, too
  few rows.
- Its terms of use reserve the site's content, databases included, and forbid
  flooding it. The script asks one page a second and only for the days it
  needs, keeps the tables (`--cache`), takes only the rates, and names the
  source.

**The ECB** — the law's source, and the check:

- `https://data-api.ecb.europa.eu/service/data/EXR/D..EUR.SP00.A?startPeriod=2026-11-09&endPeriod=2026-12-07&format=csvdata&detail=dataonly`:
  every currency, every day of the span, as CSV — `CURRENCY`, `TIME_PERIOD`,
  `OBS_VALUE` (units for one euro). A span without a rate: HTTP 404 „No
  results found“. One request covers a run.
- `https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml`, and
  `…/eurofxref-hist-90d.xml` for the last 90 days.
- **The check.** БНБ's table of a day must equal the ECB's last rate on or
  before that day. A difference: the rate is refused („не е като на ЕЦБ —
  проверете ръчно“). The ECB not answering: the rates are used, marked „не е
  сверен с ЕЦБ“.
- **`--source ecb`** takes the ECB's rates themselves: its last rate on or
  before the day. On a Bulgarian holiday that is the ECB's rate of the day,
  not БНБ's last table, so it departs from the office's rule. Use it only when
  the accountant asks, or when kik-info.com does not answer and the accountant
  agrees.

**When the sites cannot be reached.** A request that gets no answer at all (no
connection, the time ran out) is asked once more after 3 seconds; an answer,
an error page too, is final. In Claude's own environment (Claude Desktop,
claude.ai) the organization decides which sites the code may open: until
kik-info.com and data-api.ecb.europa.eu are allowed (Organization settings →
Capabilities → Code execution; new chats only), every request fails. Then:

- **a table of rates** from the accountant: `--rates "<file>"` with `rate`,
  `convert` and `bank.py`. One currency; a date and a rate per row — units of
  the currency for one euro, as БНБ and the ECB publish it (a column with the
  currency's code is allowed: rows of other currencies are left out). A day
  without a row takes the last one before it, up to 14 days. Before it is used
  the table is checked: a date twice with two rates, a row with no number or
  two, a rate that jumps more than 3% from the one before it (a mistyped digit,
  a rate the other way round) — each stops the work. Every answer names the
  table and its row: these rates are the accountant's, not checked with the
  ECB;
- never a rate from memory or from a web search.

**bnb.bg** itself is for a person to open:
`https://www.bnb.bg/Statistics/StExternalSector/StExchangeRates/StERForeignCurrencies/index.htm`.
Its protection answers automated requests with „This page can't be displayed
… incident ID“ and blocks the computer for a while, so the script does not ask
it.

## 7. What to tell and keep

- **In the hand-over**:
  - what was checked, the source and the time (VIES's `requestDate`);
  - the invalid numbers;
  - names that differ from VIES's;
  - what was not checked, and why;
  - for every converted amount, the rate, the table's date and why it is that
    day's, and whether it was checked with the ECB.
- **A consultation number** (VIES with `--requester`) is the client's evidence
  for a ВОД. Give it to the accountant with the date.
- **In the client profile notes** keep only what the accountant decided, with
  the date. For example: „2026-12-11 BG… невалиден във VIES — счетоводителят:
  без данъчен кредит“. Never keep lists of results.
