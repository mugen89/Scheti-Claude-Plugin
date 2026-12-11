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
| A currency's rate on a day; an amount in euro | БНБ (bnb.bg): the ECB's reference rates | `lookup.py rate` |

## Contents
1. Rules
2. The script
3. Numbers offline
4. VIES
5. Bulgarian companies — finansi.bg and papagal.bg
6. Exchange rates — БНБ
7. What to tell and keep

## 1. Rules

- **Send only the number or the day.** Never a client's name, an amount or a
  file.
- **Personal numbers stay on the computer.**
  - A bare 10-digit number (ЕГН or ЛНЧ) is never sent.
  - A person's VAT number (`BG` + 10 digits) goes to VIES only.
  - The script enforces both. Without the script, keep to them yourself.
- **One request at a time, about a second apart.** VIES answers bursts with
  `MS_MAX_CONCURRENT_REQ`. bnb.bg blocks the computer for a while. Never split a
  list between parallel sub-agents: give one `lookup.py` call the whole list.
- **No automated access to finansi.bg or papagal.bg** (§5). Give the
  accountant the link.
- **An answer holds at the moment of the check.** VIES says whether a number is
  valid now, not on the invoice date. Keep the time of the check (§7).
- **No network, or a service down**: say so and give the links. Never guess a
  validity or a rate.
- **The script cannot connect** — the Claude app's code environment may allow
  only some sites:
  - With a web tool that opens a URL, open the same calls yourself: the VIES
    `GET` (§4) and БНБ's one-day XML (§6). Keep the same rules — one at a time,
    no personal numbers, never finansi.bg or papagal.bg. Copy a rate digit for
    digit, and give the user the URL you read it from.
  - Without one, give the user the links; VIES has a page for people:
    `https://ec.europa.eu/taxation_customs/vies/`.

## 2. The script

```
python "<skill-dir>/scripts/lookup.py" ids <number>… | --documents <file>.documents.json
python "<skill-dir>/scripts/lookup.py" vat <number>… | --documents <file> [--requester BG…] [--max 100]
python "<skill-dir>/scripts/lookup.py" rate USD 07.12.2026 05.12.2026:1250.00 [--from-eur] [--cache <folder>]
```

- `--documents` takes every partner of a documents file: the counterparty of
  sales and purchases, the supplier of protocols. One line per partner, with its
  name and its number of documents.
- `--json` prints one JSON document for a sub-agent to read.
- `rate`: a day may carry `:amount`. The amount is in the currency and comes
  back in euro; with `--from-eur` it goes the other way.
- `--cache <folder>` keeps БНБ's tables. A month's days are then asked once
  across runs. Use `scheti-clients/_rates` in the working folder: rates are
  public, not client data.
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

Check digits, for checking without the script:

- **ЕИК, 9 digits**: the first 8 digits × 1…8, sum mod 11. If that is 10, ×
  3…10, mod 11. If 10 again, the digit is 0.
- **БУЛСТАТ, 13 digits**: the first 9 must be a valid ЕИК. Then digits 9–12 ×
  2, 7, 3, 5, mod 11. If 10: × 4, 9, 5, 7, mod 11. If 10 again: 0.
- **ЕГН**: the first 9 digits × 2, 4, 8, 5, 10, 9, 7, 3, 6, mod 11; 10 → 0.
- **ЛНЧ**: × 21, 19, 17, 13, 11, 9, 7, 3, 1, mod 10.

A wrong check digit means the number is mistyped. VIES would answer „invalid“
too, so the script does not ask it.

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

## 6. Exchange rates — БНБ

**The law.** From 1 January 2026, ЗДДС чл.26, ал.6: a tax base in a foreign
currency is converted at the last exchange rate the European Central Bank
published at the moment the tax becomes chargeable. Between two non-euro
currencies, each currency's rate to the euro is used.

**БНБ publishes those rates.** Every Bulgarian working day, around 17:00
Bulgarian time, БНБ publishes the ECB's reference rates as its table. The
numbers are the same: all 234 days of 2026 that both have are identical.

**The rule the plugin uses** — the office's web application's, and so the
office's choice: a document takes the БНБ table in force on its date. That is
the day's own table, or else the closest earlier one, up to 14 days back:

- a weekend: Friday's;
- a Bulgarian holiday: the working day's before — **the office's rule**
  (decided 2026-12-11): on a holiday the last rate published is used;
- today before about 17:00: yesterday's — the script says so; check again
  after 17:00.

**Converting.** A rate is units of the currency for one euro (USD 1.0855).

- Currency → euro: amount **÷** rate, to the cent, half away from zero. This
  is how AI Accounting converts; it was checked to the cent on real exports.
- Euro → currency: amount × rate.
- Never multiply by БНБ's column „Евро за единица чуждестранна валута“: it is
  rounded. 10 000 USD ÷ 1.0855 = 9 212.34 €, but × 0.9212 = 9 212.00 €.
- Leva: the fixed 1.95583, no table. Base and VAT each converted, to the cent
  (`open-questions.md`, item 10).

**Before 2026** БНБ's tables are in leva: leva for 1, 10, 100 or 1000 units
(`RATIO`). The script gives the amount in leva, and the rate per euro through
1.95583.

**Where БНБ and the ECB part.**

- On a Bulgarian holiday (2026: 02.01, 03.03, 10.04, 13.04, 06.05, 25.05,
  07.09, 22.09…) the ECB fixes a rate and БНБ publishes none. The plugin takes
  the day before.
- On the ECB's own holidays (01.01, and Good Friday and Easter Monday of the
  Western Easter: 03.04 and 06.04 in 2026) БНБ repeats the last ECB rate.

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

**bnb.bg's calls** (`https://www.bnb.bg/Statistics/StExternalSector/StExchangeRates/StERForeignCurrencies/index.htm`):

| call | query string | answer |
|------|--------------|--------|
| one day (what the script uses) | `?downloadOper=true&group1=first&firstDays=07&firstMonths=12&firstYear=2026&search=true&showChart=false&showChartButton=false&type=XML` | XML, below; a day without a table: an HTML page „Няма данни по избраните критерии“ |
| a period, some currencies | `?downloadOper=true&group1=second&periodStartDays=01&periodStartMonths=12&periodStartYear=2026&periodEndDays=10&periodEndMonths=12&periodEndYear=2026&valutes=USD&valutes=GBP&search=true&showChart=false&showChartButton=false&type=CSV` | CSV: a title line, `Период, Код, Валута за 1 евро, Евро за единица валута`, then a line per day: `07.12.2026, USD, 1.0865, 0.9204, GBP, …` |
| the latest table | `?download=xml&search=&lang=BG` (also `csv`, `pdf`, `MS-Excel`) | the newest table |

- A period may span about three months: a year is refused. It cannot cross
  01.01.2026, because the euro and the leva tables are apart.
- **The XML** is a `ROWSET` of `ROW`s.
  - The first `ROW` (`GOLD` 0) is the header. `TITLE` ends with the date. The
    label over `RATE` is „Чуждестранна валута за едно евро“ since 2026 and
    „Лева (BGN)“ before.
  - Every currency is a `ROW` with `GOLD` 1: `CODE`, `NAME_`, `RATE`,
    `REVERSERATE`, `CURR_DATE`, and `RATIO` in the leva tables. `GOLD` 2 is
    gold.
- **The site's protection.** A burst gets a page „This page can't be displayed
  … incident ID“. Stop, and try again after about 20 minutes.

**The ECB itself** — the law's source, the same numbers:

- `https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml`, and
  `…/eurofxref-hist-90d.xml` for the last 90 days;
- `https://data-api.ecb.europa.eu/service/data/EXR/D.USD.EUR.SP00.A?startPeriod=2026-12-01&endPeriod=2026-12-10&format=csvdata`
  (`TIME_PERIOD`, `OBS_VALUE`).

Use it only when the accountant asks, or when БНБ is down and the accountant
agrees.

## 7. What to tell and keep

- **In the hand-over**:
  - what was checked, the source and the time (VIES's `requestDate`);
  - the invalid numbers;
  - names that differ from VIES's;
  - what was not checked, and why;
  - for every converted amount, the rate, the table's date and why it is that
    day's.
- **A consultation number** (VIES with `--requester`) is the client's evidence
  for a ВОД. Give it to the accountant with the date.
- **In the client profile notes** keep only what the accountant decided, with
  the date. For example: „2026-12-11 BG… невалиден във VIES — счетоводителят:
  без данъчен кредит“. Never keep lists of results.
