# Scheti — плъгини за Claude: импорт и отчети за Счетоводство Плюс

*(English below.)*

Два плъгина в един пазар (marketplace):
- **scheti** — импорт: документите на клиента → файл за импорт в Счетоводство
  Плюс (описан първо);
- **reporting** — отчети: баланс и ОПР от експортите на Счетоводство Плюс и
  приложението към ГФО, а при поискване ОПП, ОСК, справка за ДА, икономически
  показатели и справките за НСИ (раздел „Reporting — баланс и ОПР“).

Уменията (skills) на плъгина **scheti** превръщат документите на клиента —
Excel, CSV, TXT, експорти от други програми и от AI Accounting — във файл за
импорт в **Счетоводство Плюс** (BMScety V3.0, Windows-1251): счетоводни
статии, дневник продажби и дневник покупки, а от банковото извлечение —
плащанията, които закриват фактурите, и мемориални ордери (вид 800) от таблица
със статии. Към всеки файл има преглед в Excel. Плъгинът също проверява контрагенти, превалутира и помни клиентите.

| умение | за какво |
|--------|----------|
| `prihodi` | продажби — издадени фактури, кредитни и дебитни известия, отчети за продажби |
| `razhodi` | покупки — получени фактури, разходи, чуждестранни доставчици |
| `protokoli` | протоколи за самоначисляване на ДДС (чл. 117 ЗДДС) |
| `banka` | банково извлечение — всяко плащане закрива партидата на своята фактура; и сметка във валута |
| `statii` | мемориален ордер (вид 800) от таблица със статии — производство, преоценки, корекции; процедурата на клиента остава в неговата папка |
| `eik-check` | проверка на контрагентите във файл — ЕИК, ДДС номера, VIES → Excel с резултата |
| `valuta` | превалутиране по курса на БНБ — една сума или цяла таблица → Excel |
| `klienti` | клиентите, с които сме работили: файлове, сметки, сметкоплан |
| `obratna-vrazka` | обратната връзка — запис и износ в Excel за разработчика |
| `pomosht` | списък на уменията и как се започва |

Claude разглежда файла, предлага сметки и колони в дневниците, пита за това,
което не личи от файла, сверява сумите с източника и обяснява резултата — на
български. Самият файл за импорт се пише от програмата на плъгина (същата
логика като уеб конвертора, проверена байт по байт), а не „на ръка“ от Claude.

## Инсталиране

### В приложението Claude (Desktop или claude.ai)

1. В раздела за плъгини (Plugins) изберете **Add → Add marketplace**.
2. Въведете адреса: `https://github.com/mugen89/Scheti-Claude-Plugin`
3. Инсталирайте плъгина **scheti**, а за отчетите — и **reporting**.

Трябва да е включено изпълнението на код (code execution). За новите версии
вижте „Обновяване“.

### В Claude Code

Нужен е **Python 3** на компютъра — от [python.org](https://www.python.org/downloads/);
при инсталирането отметнете „Add python.exe to PATH“. Без него уменията не
могат да работят.

```
/plugin marketplace add https://github.com/mugen89/Scheti-Claude-Plugin.git
/plugin install scheti@scheti
/reload-plugins
```

За отчетите: `/plugin install reporting@scheti`, после `/reload-plugins`.

След това включете автоматичното обновяване (веднъж):
`/plugin` → Marketplaces → scheti → Enable auto-update.

## Обновяване

- **Приложението Claude**: Customize → Plugins → менюто „⋯“ на пазара
  (marketplace) Scheti-Claude-Plugin → **Check for updates**. След това
  затворете приложението напълно (иконата до часовника → Quit) и го отворете
  пак. Само едното от двете не стига.
- **Claude Code**: с включено автоматично обновяване новата версия се зарежда
  при следващото стартиране. Ръчно: `/plugin marketplace update scheti`, после
  `/plugin` → Installed → scheti → Update now и рестарт.

Какво е новото във всяка версия: [CHANGELOG.md](CHANGELOG.md). Когато
съобщавате за проблем, посочете версията — Claude я вижда в отчета за всеки
направен файл („Плъгин scheti 0.4.1“).

## Как се използва

Напишете какво искате и дайте файла, например:

- „Направи ми файл за импорт на продажбите за ноември от `Продажби_11.xlsx`“
- „Конвертирай разходите от експорта на AI Accounting“
- „Направи протоколи за чуждестранните фактури, последният ни протокол е 0000000892“
- „Осчетоводи банката за ноември“ — с извлечението и справката за незакритите
  партиди; плащанията, чийто документ липсва, остават по 489 с номера му в
  коментара

Claude ще прегледа файла, ще предложи сметки и колони в дневниците и ще пита за
неясното — с въпроси да / не, всички наведнъж. Когато въпросите са много,
Claude прави въпросник в Excel за попълване.

Със справките от Счетоводство Плюс въпросите намаляват (Claude ги иска сам,
когато му трябват; износът в Excel от програмата се чете направо):
- „Асоциирани ИН по ЗДДС към подсметки“ — за контрагентите извън ЕС;
- „Състояние на всички партиди“ за 4111 и 4011, незакрити — за банката;
- сметкопланът — веднъж за клиент.

Към готовия файл Claude дава:
- **преглед в Excel** (`…_pregled.xlsx`) — редовете на клиента, файлът за
  импорт разписан поле по поле и сметките;
- **таблица на сметките** във файла;
- **въпроси за необичайното** — например едни и същи сметки за български и
  чуждестранни контрагенти.

Ако нещо не е наред, кажете кой документ и какво. Claude ще пита за верния
начин, ще поправи файла и ще запише забележката. С `obratna-vrazka` тя стига
до разработчика.

Решенията за всеки клиент (сметки, колони, операции) се пазят в работната
папка — `scheti-clients/<ЕИК>/`, — за да не се питат пак следващия месец. Там
са и направените файлове, сметкопланът на клиента, забележките и чий е всеки
IBAN от извлеченията. Три неща не се пазят и Claude ги пита за всеки файл,
защото в програмата се променят:
- последният номер на протокол;
- номерата на контрагентите извън ЕС — от справката „Асоциирани ИН по ЗДДС към
  подсметки“;
- кодовете на партидите за банката — от справката „Състояние на всички партиди“.

Работете винаги в една и съща папка. В обикновен разговор в claude.ai работна
папка няма и там нищо не се пази между разговорите.

**Преди първия импорт** направете архив на фирмата (или импортирайте в тестова
фирма) и сверете дневниците с източника.

## Данни

Скриптовете на плъгина работят там, където Claude изпълнява кода. В интернет
излиза само проверката `lookup.py`, когато е нужна:

- ДДС номер на контрагент към VIES (Европейската комисия) — със съгласието ви;
- само датата — към kik-info.com (таблиците на БНБ) и към ЕЦБ — за курса.

Друго от файловете не се изпраща. Самостоятелно ЕГН или ЛНЧ — никога; ДДС
номерът на физическо лице (BG + 10 цифри) се проверява само във VIES.

Това, което Claude прочете от файловете (редове, суми, имена), минава през
Claude като всеки разговор — за него важат правилата на вашия акаунт в Claude.

Паметта за клиентите (`scheti-clients`) е само в работната папка. Износът на
обратната връзка съдържа ЕИК и имена на клиенти. Преди да го изпратите извън
офиса, поискайте го без тях (Claude го прави с `--anonymize`).

## Известни ограничения

- **Банково извлечение**: само в евро и от Excel или CSV. Изпробвано е с
  извлечения на УниКредит. Нова партида за клиент не може да се отвори с
  банков документ: първо се импортират фактурите, после се прави справката.
- **Чуждестранни доставчици в дневник покупки**: критериите за колоните още се
  уточняват. Дотогава тези документи са само със заглавен ред и статия (бруто,
  без 4531, без дневник), а ДДС минава през протоколите.
- Основанията на протоколите освен „услуги“ не са потвърдени с приет файл —
  проверете първия импорт.
- Курсове на валути: Claude ги взема от таблиците на БНБ (през kik-info.com) —
  таблицата, в сила на датата на документа (в почивен или празничен ден —
  последната публикувана), — сверява всеки курс с ЕЦБ и казва кой курс е
  ползвал. Коя дата важи, когато датата на документа и данъчното
  събитие се различават, още се уточнява.
- Проверките във VIES и курсовете искат достъп до интернет от средата, в
  която Claude изпълнява кода (ec.europa.eu, kik-info.com,
  data-api.ecb.europa.eu). Ако го няма, Claude казва това и дава
  връзките.

## Reporting — баланс и ОПР (0.6.0)

Плъгинът **reporting** съставя баланса и отчета за приходите и разходите —
основата на годишния финансов отчет — от експортите на Счетоводство Плюс и
показва как се образува всяка сума.

**Какво му трябва** — експортите на програмата за годината, от 01.01 до датата
на отчета, както ги записва програмата (.XLS):
- „Аналитична оборотна ведомост“ с лист за всеки месец — задължителна;
- „Хронология“ за същите месеци — за ОПР и за разгъването до документите. Ако
  програмата я среже на 65 536 реда, дайте я на части;
- „Главна книга“ — по желание, за проверка.

**Какво прави** — три файла, всеки със свое умение. Поискайте този, който
ви трябва, или и трите:
- `otcheti` — **„Отчети … .xlsx“**: балансът и ОПР в хиляди със
  сравнителните данни, същото до цент, „Изчисления“ (от какво е всеки ред) и
  „Контроли“;
- `sapostavyane` — **„Съпоставяне … .xlsx“**: всяка сметка (или контрагент) със
  статията си от падащ списък; формите и контролите са формули върху този
  избор. Счетоводителят сменя статия и вижда отчета, а Claude записва избора
  като правило за клиента;
- `razgavaem-otchet` — **„Разгъваем отчет … .html“**: отваря се в браузъра,
  без интернет: от реда до сметките и контрагентите, до месеците на сметката
  (начално салдо + обороти = крайно, сверено с ведомостта), до статиите и
  документа.

Изборите за всеки клиент се пазят в `scheti-clients/<ЕИК>/reporting.json` и
следващият отчет ги следва.

**Годишното приключване** — в този ред:
1. **Преглед.** Прегледайте „Отчети … .xlsx“ в Excel, оправете каквото трябва и
   върнете файла на Claude. Той сверява всяка сума с книгите и записва ГФО като
   прегледан. Другите две тръгват само оттам, за да са едни и същи числата
   навсякъде.
2. `prilozhenie` — **„Приложение … .docx“**: приложението към ГФО в Word —
   фирмата, счетоводната политика, таблица зад всеки ред на баланса и ОПР,
   свързаните лица и другите оповестявания. Каквото книгите не показват, Claude
   пита, докато прави документа, с предложение, където може. Отговаряте в
   разговора или в жълтите места в Word. Всяко изречение може да се смени и
   остава така за клиента.
3. `god-nsi` — **„ГОД … .xlsx“**, когато го поискате: справки 4–8 от годишния
   отчет за дейността към НСИ, с неговите редове и кодове. Числата се въвеждат в
   системата на НСИ от книгата.

Отговорите се пазят за клиента (`annual.json`) и догодина се предлагат пак.

**Отделни отчети** — всеки със свое умение; Claude ги прави само когато ги
поискате по име:
- `parichni-potoci` — **„Парични потоци … .xlsx“**: ОПП по прекия метод;
- `sobstven-kapital` — **„Собствен капитал … .xlsx“**: ОСК;
- `dalgotraini-aktivi` — **„Дълготрайни активи … .xlsx“**: справката за
  нетекущите активи;
- `pokazateli` — **„Показатели … .xlsx“**: икономическите показатели.

Всеки е Excel с живи формули: формата в хиляди и до цент (показателите — с
превключвател), движенията с жълт падащ списък за реда и контролите спрямо
баланса и ОПР.

**Вид.** Балансът и ОПР са оцветени по страна и ниво: активът и приходите в
зелено, пасивът и разходите в червено, разделите и групите в по-светли
тонове, а предходната година — с една степен по-тъмна. Така е в „Отчети“ и в
„Разгъваем отчет“ (там и в тъмна тема, и при печат).

**История и обратна връзка** — умението `obratna-vrazka-otcheti`. Всеки
отчет се записва в историята на клиента (до неговия `reporting.json`), а
забележките и решенията на счетоводителя — в дневник за разработчика
(R-0001, R-0002 …). Кажете „изпрати лога на отчетите“: Claude прави Excel
файл (и копие .json) с обратната връзка, историята и правилата на клиентите —
изпратете го на разработчика. Файлът е с имената на клиентите; ако ще излезе
от офиса, кажете — имената на клиентите, контрагентите и файловете се
заменят.

**Инсталиране.** От същия пазар: в приложението Claude — Customize → Plugins →
пазарът Scheti-Claude-Plugin → **reporting** → Install. Ако пазарът е добавен
отпреди, първо „⋯“ → Check for updates и пълен рестарт на приложението, за да
се появи новият плъгин. В Claude Code: `/plugin marketplace update scheti`,
после `/plugin install reporting@scheti` и `/reload-plugins`.

**Данни.** Скриптовете на reporting не излизат в интернет. Файловете
съдържат книгите на клиента — разгъваемият отчет има всички статии за
периода, а ОПП, ОСК и справката за ДА — статиите на своите движения: пазете ги
в папката на клиента и ги давайте само на онзи, който може
да ги види. Приложението се публикува с ГФО: ЕГН, рождени дати и домашни адреси
не се приемат в него. Историята и дневникът за разработчика не съдържат статиите —
само итоговете, проверките и забележките, а за приложението — кои въпроси са
отговорени, без самите отговори.

**Ограничения:**
- пълните форми по НСС, ОПР по същност; съкратените форми за микро и малки
  предприятия и докладът за дейността още ги няма;
- приложението и справките за НСИ още не са сверени с подадени: прочетете ги
  докрай, преди да ги подпишете или подадете. Формите на НСИ са тези за 2025 г. —
  за 2026 г. книгата е само за проба, докато излязат новите;
- изпробван е с книгите на една фирма — проверявайте всеки отчет: листа
  „Контроли“ и въпросите с „?“;
- правилата за сметките са типичните; на първия отчет за клиент Claude пита
  за неговите.

## Лиценз

MIT — вижте [LICENSE](LICENSE). Плъгинът се предоставя „както е“, без
гаранции: проверявайте всеки импорт.

---

## English

A Claude plugin whose skills (`prihodi` sales, `razhodi` purchases,
`protokoli` self-assessed VAT protocols, `banka` bank statements, `statii`
memorial orders from a table of entries) turn a
client's documents (Excel, CSV, TXT, other programs' exports, AI Accounting
exports) into the import file of the Bulgarian accounting program Счетоводство
Плюс (BMScety V3.0, Windows-1251), with the VAT sales and purchases diaries. A
bank statement becomes one document whose entries close the open invoices. Every file comes with
an Excel review workbook, the table of the accounts it books, and yes/no
questions on anything unusual.

More skills:
- `eik-check` checks partners' ЕИК and VAT numbers, VIES included, into Excel;
- `valuta` converts amounts by БНБ's rates;
- `klienti` recalls the clients worked with, by ЕИК, and keeps their chart of
  accounts;
- `statii` checks a table of entries outside the VAT diaries (production, a
  revaluation, corrections) against the client's reports and writes it as a
  memorial order; a client's own monthly procedure stays in that client's
  folder;
- `obratna-vrazka` records the accountants' feedback and exports it;
- `pomosht` lists the skills.

The records stay in the working folder's `scheti-clients`. Claude talks to the
user in Bulgarian.

**Reporting** (`reporting@scheti`, 0.6.0) builds the balance sheet and the
income statement — the core of the annual financial statements — from
Счетоводство Плюс's exports (the analytic trial balance with a sheet per month,
the journal, optionally the general ledger), with a skill for each output:
`otcheti` writes the forms in thousands with the comparatives;
`sapostavyane` a workbook where the accountant confirms which line each account
goes to (drop-downs, formulas, checks), read back as the client's rules;
`razgavaem-otchet` an offline HTML report that opens every line down to the
accounts, partners, entries and documents. Full НСС forms only for now.
The accountant goes through the forms in Excel and gives them back; every figure
is compared with the books and the statements are recorded as checked. Only from
checked statements come `prilozhenie`, the notes as a Word document — what the
books cannot say is asked while it is made, with a proposal where there is one,
and kept for the client and the next year — and, when asked for, `god-nsi`, forms
4–8 of the yearly report to the National Statistical Institute (the forms for
2025; a trial only for later years). Neither has been compared with a filed one
yet: read them through before signing or filing.
Four separate reports, each its own skill and built only when asked for by
name, are Excel workbooks with live formulas: the cash-flow statement by the
direct method (`parichni-potoci`), the statement of changes in equity
(`sobstven-kapital`), the non-current assets schedule (`dalgotraini-aktivi`)
and the economic ratios (`pokazateli`).
The statements are coloured by side and level (assets and income green,
liabilities and expenses red), in the forms and in the HTML report.
Every report is recorded in the client's history, and
`obratna-vrazka-otcheti` records the accountants' feedback and decisions and
exports them, with the history, for the developer (optionally anonymized).

**Install.** Claude app: Plugins → Add → Add marketplace →
`https://github.com/mugen89/Scheti-Claude-Plugin` → install `scheti` (code
execution on). Claude Code (needs Python 3):
`/plugin marketplace add https://github.com/mugen89/Scheti-Claude-Plugin.git`, then
`/plugin install scheti@scheti` and `/reload-plugins`; turn on auto-update for
the `scheti` marketplace in `/plugin`. `reporting` installs the same way, from
the same marketplace (`reporting@scheti`).

**Updates** come from this repository: a new version number in a plugin's
`.claude-plugin/plugin.json` reaches every installed copy (what changed:
[CHANGELOG.md](CHANGELOG.md)).

License: MIT.
