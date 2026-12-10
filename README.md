# Scheti — плъгин за Claude: импорт в Счетоводство Плюс

*(English below.)*

Плъгин за Claude с три умения (skills), които превръщат документите на
клиента — Excel, CSV, TXT, експорти от други програми и от AI Accounting — във
файл за импорт в **Счетоводство Плюс** (BMScety V3.0, Windows-1251):
счетоводни статии, дневник продажби и дневник покупки.

| умение | за какво |
|--------|----------|
| `prihodi` | продажби — издадени фактури, кредитни и дебитни известия, отчети за продажби |
| `razhodi` | покупки — получени фактури, разходи, чуждестранни доставчици |
| `protokoli` | протоколи за самоначисляване на ДДС (чл. 117 ЗДДС) |

Claude разглежда файла, предлага сметки и колони в дневниците, пита за това,
което не личи от файла, сверява сумите с източника и обяснява резултата — на
български. Самият файл за импорт се пише от програмата на плъгина (същата
логика като уеб конвертора, проверена байт по байт), а не „на ръка“ от Claude.

## Инсталиране

### В приложението Claude (Desktop или claude.ai)

1. В раздела за плъгини (Plugins) изберете **Add → Add marketplace**.
2. Въведете адреса: `https://github.com/mugen89/Scheti-Claude-Plugin`
3. Инсталирайте плъгина **scheti**.

Трябва да е включено изпълнението на код (code execution). Новите версии
пристигат сами.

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

- **Приложението Claude** обновява плъгина само.
- **Claude Code**: с включено автоматично обновяване новата версия се зарежда
  при следващото стартиране. Ръчно: `/plugin marketplace update scheti`, после
  `/plugin` → Installed → scheti → Update now и рестарт.

Какво е новото във всяка версия: [CHANGELOG.md](CHANGELOG.md). Когато
съобщавате за проблем, посочете версията — Claude я вижда в отчета за всеки
направен файл („Плъгин scheti 0.1.0“).

## Как се използва

Напишете какво искате и дайте файла, например:

- „Направи ми файл за импорт на продажбите за ноември от `Продажби_11.xlsx`“
- „Конвертирай разходите от експорта на AI Accounting“
- „Направи протоколи за чуждестранните фактури, последният ни протокол е 0000000892“

Claude ще прегледа файла, ще предложи сметки и колони в дневниците и ще пита за
неясното. Решенията за всеки клиент (сметки, колони, номерация) се пазят в
работната папка — `scheti-clients/<ЕИК>/` — за да не се питат пак следващия
месец. В обикновен разговор в claude.ai работна папка няма и там решенията не
се пазят между разговорите.

**Преди първия импорт** направете архив на фирмата (или импортирайте в тестова
фирма) и сверете дневниците с източника.

## Данни

Скриптовете на плъгина не изпращат нищо никъде. Това, което Claude прочете от
файловете (редове, суми, имена), минава през Claude като всеки разговор — за
него важат правилата на вашия акаунт в Claude.

## Известни ограничения

- **Чуждестранни доставчици в дневник покупки**: критериите за колоните още се
  уточняват. Дотогава тези документи са само със заглавен ред и статия (бруто,
  без 4531, без дневник), а ДДС минава през протоколите.
- Основанията на протоколите освен „услуги“ не са потвърдени с приет файл —
  проверете първия импорт.
- Курсове на валути няма: сумите във валута трябва да са преизчислени в евро.
- Стар формат `.xls`: запазете файла като `.xlsx` (в Claude Code може и
  `pip install xlrd`).

## Лиценз

MIT — вижте [LICENSE](LICENSE). Плъгинът се предоставя „както е“, без
гаранции: проверявайте всеки импорт.

---

## English

A Claude plugin with three skills (`prihodi` sales, `razhodi` purchases,
`protokoli` self-assessed VAT protocols) that turn a client's documents (Excel,
CSV, TXT, other programs' exports, AI Accounting exports) into the import file
of the Bulgarian accounting program Счетоводство Плюс (BMScety V3.0,
Windows-1251), with the VAT sales and purchases diaries. Claude talks to the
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
