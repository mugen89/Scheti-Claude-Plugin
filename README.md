# Scheti — плъгин за Claude: импорт в Счетоводство Плюс

*(English below.)*

Плъгин за Claude, чиито умения (skills) превръщат документите на клиента —
Excel, CSV, TXT, експорти от други програми и от AI Accounting — във файл за
импорт в **Счетоводство Плюс** (BMScety V3.0, Windows-1251): счетоводни
статии, дневник продажби и дневник покупки. Към всеки файл има преглед в
Excel. Плъгинът също проверява контрагенти, превалутира и помни клиентите.

| умение | за какво |
|--------|----------|
| `prihodi` | продажби — издадени фактури, кредитни и дебитни известия, отчети за продажби |
| `razhodi` | покупки — получени фактури, разходи, чуждестранни доставчици |
| `protokoli` | протоколи за самоначисляване на ДДС (чл. 117 ЗДДС) |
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
3. Инсталирайте плъгина **scheti**.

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
направен файл („Плъгин scheti 0.2.1“).

## Как се използва

Напишете какво искате и дайте файла, например:

- „Направи ми файл за импорт на продажбите за ноември от `Продажби_11.xlsx`“
- „Конвертирай разходите от експорта на AI Accounting“
- „Направи протоколи за чуждестранните фактури, последният ни протокол е 0000000892“

Claude ще прегледа файла, ще предложи сметки и колони в дневниците и ще пита за
неясното — с въпроси да / не, всички наведнъж. Когато въпросите са много,
Claude прави въпросник в Excel за попълване.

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
са и направените файлове, сметкопланът на клиента и забележките. Две неща не
се пазят и Claude ги пита за всеки файл, защото в програмата може да са
въведени други на ръка: последният номер на протокол и номерата на
контрагентите извън ЕС (от справката „Асоциирани ИН по ЗДДС към подсметки“). Работете
винаги в една и съща папка. В обикновен разговор в claude.ai работна папка
няма и там нищо не се пази между разговорите.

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
- Стар формат `.xls`: запазете файла като `.xlsx` (в Claude Code може и
  `pip install xlrd`).

## Лиценз

MIT — вижте [LICENSE](LICENSE). Плъгинът се предоставя „както е“, без
гаранции: проверявайте всеки импорт.

---

## English

A Claude plugin whose skills (`prihodi` sales, `razhodi` purchases,
`protokoli` self-assessed VAT protocols) turn a client's documents (Excel, CSV,
TXT, other programs' exports, AI Accounting exports) into the import file of
the Bulgarian accounting program Счетоводство Плюс (BMScety V3.0,
Windows-1251), with the VAT sales and purchases diaries. Every file comes with
an Excel review workbook, the table of the accounts it books, and yes/no
questions on anything unusual.

More skills:
- `eik-check` checks partners' ЕИК and VAT numbers, VIES included, into Excel;
- `valuta` converts amounts by БНБ's rates;
- `klienti` recalls the clients worked with, by ЕИК, and keeps their chart of
  accounts;
- `obratna-vrazka` records the accountants' feedback and exports it;
- `pomosht` lists the skills.

The records stay in the working folder's `scheti-clients`. Claude talks to the
user in Bulgarian.

**Install.** Claude app: Plugins → Add → Add marketplace →
`https://github.com/mugen89/Scheti-Claude-Plugin` → install `scheti` (code
execution on). Claude Code (needs Python 3):
`/plugin marketplace add https://github.com/mugen89/Scheti-Claude-Plugin.git`, then
`/plugin install scheti@scheti` and `/reload-plugins`; turn on auto-update for
the `scheti` marketplace in `/plugin`.

**Updates** come from this repository: a new version number in
`plugins/scheti/.claude-plugin/plugin.json` reaches every installed copy (what
changed: [CHANGELOG.md](CHANGELOG.md)).

License: MIT.
