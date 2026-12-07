# ProxBox — مرجع کامل پروژه (فارسی)

> این یک سند مستقل است. هر چیزی که برای فهمیدن، اجرا، توسعه و تغییر پروژه لازم
> است این‌جاست. نسخه‌ی انگلیسی همین سند: `docs/PROJECT.en.md`.
>
> نسخه‌ی این اسنپ‌شات: **v1.0.1** · ریشه‌ی پروژه: همان‌جایی که استخراج می‌کنید (مثلاً `~/proxbox`)
> (همه‌ی مسیرهای زیر نسبت به ریشه‌ی پروژه‌اند مگر اینکه مطلق نوشته شده باشند.)

---

## ۱) ProxBox چیست؟

ProxBox یک **کلاینت پروکسی خودکفا** برای سرور لینوکسی است که این اجزا را با هم
ترکیب می‌کند:

- **mihomo** (هسته‌ی Clash.Meta، باینری همراه پروژه) به‌عنوان موتور پروکسی؛
- یک یا چند **منبع اشتراک** (لیست base64 از `ss://` یا YAML کلش) که با پایتون
  دانلود و به‌صورت محلی کش می‌شود؛
- **۱۵ تسک آماده**: هر تسک = یک لیسنر mixed (SOCKS5 + HTTP) + یک لیسنر
  SOCKS5-only + یک گروه پروکسی mihomo؛
- رَپِرهای **proxychains4** (`./px`، `./proxbox-cli run`، aliasهای تولیدشده)؛
- رَپِرهای محیط **SOCKS5** (`./sx`، aliasهای تولیدشده)؛
- سرورهای **Shadowsocks / هر پروتکل دیگر** که خودت داری (اختیاری)؛
- **آپدیت خودکار** منابع با کران‌جاب کاربر؛
- venv پایتون ایزوله و صفر پکیج سراسری.

پروژه طوری طراحی شده که **قابل جابه‌جایی** باشد (به پوشه‌ی خودش قفل است) و
**حذفش امن** باشد (ببین `uninstall.sh`).

### اهداف طراحی

1. هر تسک یک پورت محلی پایدار دارد که هرگز نیاز به ویرایش دستی YAML ندارد.
2. نودهای مرده‌ی عمومی به‌صورت خودکار جایگزین می‌شوند (`url-test` / `pick`).
3. کاربر فقط `settings.yaml` را ویرایش می‌کند؛ هر چیزی زیر `runtime/` تولیدی است.
4. فایل سراسری `/etc/proxychains4.conf` هرگز دست نمی‌خورد (همیشه `-f <کانفیگ پروژه>`).
5. منابع حتی وقتی کلاینت Go TLS در mihomo نمی‌تواند به Cloudflare وصل شود،
   خودکار آپدیت می‌شوند.

### اهداف غیرهدف

- سرویس‌دهی به کلاینت‌های LAN به‌صورت پیش‌فرض (`allow-lan: false`؛ همه‌ی
  لیسنرها روی loopback).
- رابط گرافیکی.
- تضمین سرعت/پایداری نودهای عمومی رایگان — چنین تضمینی وجود ندارد.
- دور زدن محدودیت‌های proxychains4 (باینری‌های استاتیک / UDP).

---

## ۲) وضعیت فعلی استقرار

| مورد | مقدار |
|---|---|
| نسخه | `1.0.1` (`proxbox/__init__.py`) |
| حالت سرویس | یونیت systemd `/etc/systemd/system/proxbox.service` (فعال) |
| کاربر یونیت | کاربری که با sudo نصب کرده (اکنون `root`) |
| باینری mihomo | `bin/mihomo` — Mihomo Meta v1.19.34 linux amd64 |
| کنترلر | `127.0.0.1:9090`، سکرت `proxbox-change-me` |
| اشتراک | `https://shadowmere.xyz/api/b64sub/` (+ میرور مرده) |
| کش provider | `runtime/providers/shadowmere.yaml` (حدود ۳۰۰–۳۱۰ نود) |
| تسک‌ها | ۱۵ (پورت mixed `1081–1095`، پورت socks `2081–2095`) |
| آپدیت خودکار | کران‌جاب کاربر، هر ۳۰ دقیقه، لاگ `logs/autoupdate.log` |
| پایتون | `venv/` محلی پروژه (در این اسنپ‌شات Python 3.14) |

تسک‌های فعلی (همین جدول در `./proxbox-cli -h` و `./px -l` هم چاپ می‌شود):

| # | نام | mixed | socks | استراتژی | فیلتر (خلاصه) |
|---|---|---|---|---|---|
| ۱ | `task1-eu` | 1081 | 2081 | url-test | کشورهای EU |
| ۲ | `task2-fastest` | 1082 | 2082 | url-test | همه‌ی نودها |
| ۳ | `task3-manual` | 1083 | 2083 | select | همه‌ی نودها |
| ۴ | `task4-us` | 1084 | 2084 | url-test | United States |
| ۵ | `task5-japan` | 1085 | 2085 | url-test | Japan |
| ۶ | `task6-singapore` | 1086 | 2086 | url-test | Singapore |
| ۷ | `task7-uk` | 1087 | 2087 | url-test | United Kingdom |
| ۸ | `task8-germany` | 1088 | 2088 | url-test | Germany |
| ۹ | `task9-netherlands` | 1089 | 2089 | url-test | Netherlands |
| ۱۰ | `task10-canada` | 1090 | 2090 | url-test | Canada |
| ۱۱ | `task11-turkey` | 1091 | 2091 | url-test | Türkiye |
| ۱۲ | `task12-asia` | 1092 | 2092 | url-test | Asia |
| ۱۳ | `task13-rotate` | 1093 | 2093 | load-balance | همه‌ی نودها |
| ۱۴ | `task14-eu-manual` | 1094 | 2094 | select | کشورهای EU |
| ۱۵ | `task15-us-manual` | 1095 | 2095 | select | United States |

---

## ۳) معماری و مسیر داده

```
settings.yaml
    │  load_settings()  (ادغام با پیش‌فرض‌ها + اعتبارسنجی)
    ▼
./proxbox-cli setup
    ├── refresh_sources()        پایتون هر منبع را دانلود می‌کند (UA مرورگر)
    │      └── runtime/providers/<source>.yaml     (YAML با کلید `proxies:`)
    └── generate_configs()
           ├── runtime/config.yaml                 (کانفیگ mihomo)
           ├── runtime/proxychains/<task>.conf     (یکی برای هر تسک)
           ├── runtime/tasks.tsv                   (index/name/ports)
           ├── runtime/aliases.sh                  (px1..pxN، sx1..sxN)
           └── bin/aliases/pxN، bin/aliases/sxN    (رَپِر اجرایی)

mihomo (systemd یا پس‌زمینه)
    ├── proxy-providers: type=file -> runtime/providers/*.yaml
    ├── proxy-groups: یکی برای هر تسک (url-test/select/fallback/load-balance)
    └── listeners:
           mixed 127.0.0.1:<port>       -> گروه
           socks 127.0.0.1:<socks_port> -> گروه

فرمان کاربر
    ├── ./px <task> <cmd>  -> proxychains4 -f runtime/proxychains/<task>.conf
    └── ./sx <task> <cmd>  -> ALL_PROXY/HTTP(S)_PROXY = socks5h://127.0.0.1:<socks>
                                  │
                                  ▼
                            گروه mihomo -> نود Shadowsocks انتخاب‌شده -> اینترنت

کران (هر N دقیقه)
    └── ./proxbox-cli update
           ├── refresh_sources() (بازنویسی YAML پرووایدر)
           ├── PUT /providers/proxies/<name>   (رفرش provider فایلی)
           └── pick() برای گروه‌های select     (سریع‌ترین نود زنده)
```

نکته‌ی کلیدی: **لیسنرها مستقیماً به یک گروه پروکسی وصل‌اند** (فیلد
`listeners[].proxy`)، بنابراین ترافیک لیست هیچ‌وقت از `rules` عبور نمی‌کند.
`MATCH,DIRECT` فقط به‌عنوان یک fallback بی‌ضرر وجود دارد.

---

## ۴) نقشه‌ی فایل‌ها

```
proxbox/
├── settings.yaml              ← تنها نقطه‌ی ویرایش معمول
├── proxbox-cli                ← رَپِر bash: CLI پایتون را داخل venv اجرا می‌کند
├── px                         ← رانر عمومی proxychains4
├── sx                         ← رانر عمومی محیط SOCKS5
├── aliases.sh                 ← source کن: px1..pxN / sx1..sxN در شل
├── start.sh / stop.sh / status.sh   ← میان‌بر proxbox-cli start/stop/status
├── install.sh                 ← نصب‌کننده‌ی کامل
├── uninstall.sh               ← توقف + حذف یونیت + حذف کران + حذف پوشه
├── requirements.txt           ← requests، PyYAML، PySocks (فقط venv)
├── LICENSE                    ← MIT
├── README.fa.md / README.en.md
├── docs/
│   ├── PROJECT.fa.md          ← همین سند
│   ├── PROJECT.en.md          ← نسخه‌ی انگلیسی همین سند
│   ├── TUTORIAL.fa.md         ← آموزش قدم‌به‌قدم
│   └── TUTORIAL.en.md
├── proxbox/                   ← پکیج پایتون (داخل venv اجرا می‌شود)
│   ├── __init__.py            ← __version__، PROVIDER_NAME، SERVICE_NAME
│   ├── paths.py               ← همه‌ی مسیرهای مطلق پروژه
│   ├── settings.py            ← پیش‌فرض‌ها، ادغام، اعتبارسنجی، نرمال‌سازی منابع
│   ├── configgen.py           ← settings -> کانفیگ mihomo، proxychains، aliasها، tsv
│   ├── fetcher.py             ← دانلود/پارس/کش منابع به YAML پروکسی‌ها
│   ├── controller.py          ← کلاینت REST API mihomo
│   ├── tester.py              ← تست IP خروجی / IP مستقیم
│   └── cli.py                 ← فرمان‌های argparse و پیاده‌سازی‌شان
├── templates/
│   ├── proxychains.conf.tmpl  ← متغیرها: ${CONF_PATH}، ${LISTEN}، ${PORT}
│   └── proxbox.service.tmpl   ← متغیرها: ${SERVICE_USER}، ${PROJECT_DIR}، ...
├── bin/
│   ├── mihomo                 ← هسته‌ی همراه (amd64؛ arm64 هنگام نصب دانلود می‌شود)
│   ├── mihomo.sha256          ← sha256 برای install.sh
│   └── aliases/               ← px1..pxN و sx1..sxN تولیدشده
├── runtime/                   ← تولیدی، ویرایش نکن
│   ├── config.yaml
│   ├── providers/<name>.yaml
│   ├── proxychains/<task>.conf
│   ├── tasks.tsv
│   ├── aliases.sh
│   ├── proxbox.service        ← کپی یونیت تولیدشده (اگر با root نصب شود)
│   ├── mihomo.pid             ← فقط حالت پس‌زمینه
│   └── cache.db               ← کش mihomo
├── logs/
│   ├── mihomo.log             ← فقط حالت پس‌زمینه (systemd -> journalctl)
│   └── autoupdate.log         ← خروجی کران
└── venv/                      ← محیط پایتون ایزوله
```

مصنوعات سطح سیستم که پروژه می‌سازد:

| مصنوع | سازنده | حذف‌کننده |
|---|---|---|
| پکیج apt `proxychains4` | `install.sh` اگر نبود | عمداً می‌ماند؛ `sudo apt purge proxychains4` |
| `/etc/systemd/system/proxbox.service` | `install.sh` (root) | `uninstall.sh` |
| خط کران‌تاب کاربر `# proxbox-autoupdate` | `install.sh` / `proxbox-cli autoupdate --install` | `uninstall.sh` / `--remove` |

هیچ چیز دیگری خارج از پوشه‌ی پروژه نوشته نمی‌شود.

---

## ۵) نصب، شروع، توقف، حذف

### نصب

```bash
cd ~/proxbox
./install.sh                    # نصب کامل (systemd اگر root، شروع، تست، doctor)
sudo ./install.sh               # نصب/فعال‌سازی یونیت systemd هم انجام می‌شود
```

فلگ‌ها:

| فلگ | اثر |
|---|---|
| `--no-systemd` | یونیت systemd نصب نشود |
| `--no-start` | فقط نصب؛ mihomo را شروع نکن |
| `--no-autoupdate` | کران‌جاب رفرش نصب نشود |
| `--force-download` | باینری mihomo دوباره دانلود شود |

نصب‌کننده به‌ترتیب این کارها را انجام می‌دهد:

1. بررسی معماری و اعتبارسنجی sha256 باینری `bin/mihomo` (در صورت نیاز
   `mihomo-linux-<arch>-<ver>.gz` را دانلود می‌کند)؛
2. ساخت `venv/` ایزوله و `pip install -r requirements.txt` داخل آن؛
3. `apt install proxychains4` اگر نبود؛
4. `./proxbox-cli setup` (دانلود منابع + تولید `runtime/`)؛
5. `./proxbox-cli autoupdate --install` (کران‌جاب کاربر)؛
6. تولید/نصب یونیت systemd (فقط root)؛
7. شروع + تست دود + `doctor`.

### مدیریت سرویس

```bash
./proxbox-cli start | stop | restart | status
# حالت systemd:
sudo systemctl status proxbox
sudo systemctl restart proxbox
journalctl -u proxbox -e
```

`proxbox-cli start` یونیت را تشخیص می‌دهد: اگر
`/etc/systemd/system/proxbox.service` وجود داشته باشد از `systemctl` استفاده
می‌کند، وگرنه `bin/mihomo -d runtime` را در پس‌زمینه اجرا و
`runtime/mihomo.pid` را می‌نویسد.

بعد از شروع، تا ۳۰ ثانیه منتظر **همه‌ی پورت‌های mixed و socks** می‌ماند، سپس
انتخاب خودکار گروه‌های select را اجرا می‌کند.

### حذف

```bash
./uninstall.sh          # تأیید می‌خواهد
./uninstall.sh --yes
```

یونیت را غیرفعال/حذف می‌کند، mihomo پس‌زمینه را متوقف می‌کند، خط کران‌تاب
آپدیت کاربر جاری را برمی‌دارد و سپس کل پوشه‌ی پروژه را پاک می‌کند.

---

## ۶) `settings.yaml` — مرجع کامل

`settings.yaml` تنها منبع حقیقت است. بعد از هر تغییر:

```bash
./proxbox-cli setup && ./proxbox-cli restart
```

`settings.py` مقادیر کاربر را با `DEFAULTS` ادغام می‌کند (ادغام سطحی برای
دیکشنری‌ها) و سپس اعتبارسنجی می‌کند. کلیدهای اختیاری جاافتاده به پیش‌فرض
برمی‌گردند.

### ۶.۱ `subscription:` (حالت تک‌منبع)

| فیلد | نوع | پیش‌فرض | معنی |
|---|---|---|---|
| `url` | str | `https://shadowmere.xyz/api/b64sub/` | آدرس منبع؛ لیست base64 `ss://` **یا** YAML کلش |
| `mirror_url` | str | `https://old.shadowmere.akiel.dev/api/b64sub` | آدرس جایگزین که `fetch_source` / `list-sources` / `doctor` امتحان می‌کند |
| `user_agent` | str | UA کروم ۱۲۶ | به‌عنوان UA فرستاده می‌شود؛ Cloudflare بدون UA مرورگری ۴۰۳ می‌دهد |
| `interval_seconds` | int | `1800` | بازه‌ی رفرش؛ در گام کران استفاده می‌شود (بخش ۹) |
| `exclude_filter` | str | `""` (فایل settings از `(?i)iran\|tehran` استفاده می‌کند) | regex؛ نام نودهای منطبق حذف می‌شوند |

نکته‌ی مهم: اسلش انتهایی در URL فعلی از ریدایرکت ۳۰۱ کلادفلر جلوگیری می‌کند و
دانلود را پایدارتر کرده است.

### ۶.۲ `subscriptions:` (حالت چندمنبعی، اختیاری)

وقتی غیرخالی باشد، **این لیست جایگزین `subscription:` به‌عنوان لیست منابع
می‌شود**. `subscription:` همچنان برای تأمین پیش‌فرض `mirror_url`، `user_agent`،
`interval_seconds` و `exclude_filter` برای آیتم‌هایی که آن‌ها را ندارند استفاده
می‌شود.

```yaml
subscriptions:
  - name: shadowmere
    url: "https://shadowmere.xyz/api/b64sub/"
    interval_seconds: 1800
    exclude_filter: "(?i)iran|tehran"
  - name: second-source
    url: "https://example.com/api/b64sub"
    user_agent: "Mozilla/5.0 ..."      # اختیاری
    mirror_url: ""                     # اختیاری
    interval_seconds: 3600             # اختیاری
    exclude_filter: ""                 # اختیاری
```

- `name` پاک‌سازی می‌شود (`[^A-Za-z0-9_.-]` → `_`) و باید یکتا باشد؛ همین نام
  شناسه‌ی provider در mihomo و نام فایل کش
  `runtime/providers/<name>.yaml` می‌شود.
- هر provider در همه‌ی گروه‌های تسک وارد می‌شود (`include-all-providers: true`).
- گام کران از **کوچک‌ترین** `interval_seconds` بین همه‌ی منابع استفاده می‌کند.

### ۶.۳ `general:`

| فیلد | نوع | پیش‌فرض | معنی |
|---|---|---|---|
| `listen` | str | `127.0.0.1` | آدرس bind همه‌ی لیسنرها؛ برای امنیت loopback بماند |
| `log_level` | str | `info` | `debug`، `info`، `warning`، `error`، `silent` |
| `controller_host` | str | `127.0.0.1` | هاست REST API mihomo |
| `controller_port` | int | `9090` | پورت REST API mihomo |
| `controller_secret` | str | `proxbox-change-me` | توکن Bearer برای REST API؛ عوضش کن |
| `health_check_url` | str | `https://www.gstatic.com/generate_204` | آدرسی که از طریق هر نود تست می‌شود |
| `health_check_interval` | int | `300` | فاصله‌ی health-check نودها (ثانیه) |

### ۶.۴ `fastest:` — سیاست پرسرعت‌ترین سرور

هر گروه `url-test` تولیدشده با `tolerance: 0`، `lazy: false` و
`expected-status: 204` ساخته می‌شود؛ یعنی همیشه روی نود زنده با کمترین
تاخیر اندازه‌گیری‌شده قرار می‌گیرد. `./proxbox-cli fastest` از همان تاریخچه‌ی
سلامت استفاده می‌کند و سرورها را بر اساس ms رتبه‌بندی می‌کند؛
`./proxbox-cli maintain` (که در کران هم نصب می‌شود) نودهای مرده یا خیلی کند را
جایگزین می‌کند.

| فیلد | نوع | پیش‌فرض | معنی |
|---|---|---|---|
| `enabled` | bool | `true` | اعمال سیاست پرسرعت‌ترین سرور |
| `tolerance_ms` | int | `0` | تحمل `url-test`؛ ۰ = به‌محض وجود نود سریع‌تر سوییچ کن |
| `lazy` | bool | `false` | `false` = هر بازه دوباره تست کن، نه فقط هنگام استفاده |
| `stale_after_seconds` | int | `600` | تاخیر قدیمی‌تر از این مقدار ناشناخته تلقی و دوباره تست می‌شود |
| `top_n` | int | `15` | تعداد سرورهای `runtime/fastest.txt` و `runtime/fastest.yaml` |
| `max_delay_ms` | int | `0` | سرورهای کندتر از این مقدار نادیده گرفته شوند؛ ۰ = بی‌نهایت |
| `replace_slower` | bool | `true` | جایگزینی نود زنده ولی خیلی کند در گروه‌های `select` |
| `slower_margin_ms` | int | `50` | حداقل بهبود لازم برای جایگزینی یک نود زنده |
| `watchdog_minutes` | int | `2` | بازه‌ی کران برای جایگزینی سرور مرده/کند |

### ۶.۵ `tasks:` — هسته

هر تسک این‌ها را تولید می‌کند:

1. یک لیسنر `mixed` روی `port` (SOCKS5 + HTTP)؛
2. اختیاری یک لیسنر `socks` روی `socks_port` (فقط SOCKS5)؛
3. یک گروه پروکسی mihomo با نام تسک؛
4. `runtime/proxychains/<name>.conf`؛
5. aliasهای `pxN`/`sxN` و یک ردیف در `runtime/tasks.tsv`.

| فیلد | اجباری | نوع | معنی |
|---|---|---|---|
| `name` | بله | str | یکتا؛ گروه + نام فایل proxychains + برچسب alias |
| `port` | بله | int 1024–65535 | لیسنر mixed؛ یکتا بین همه‌ی پورت‌های mixed+socks |
| `socks_port` | خیر | int 1024–65535 | لیسنر فقط SOCKS5؛ یکتا بین همه‌ی پورت‌های mixed+socks |
| `strategy` | بله | enum | `url-test`، `select`، `fallback`، `load-balance` |
| `filter` | خیر | str/regex | فیلتر نام نود، به‌طور قراردادی case-insensitive؛ `""` = همه |
| `lb_strategy` | خیر | str | فقط load-balance: `round-robin` (پیش‌فرض)، `consistent-hashing`، `sticky-sessions` |

قواعد اعتبارسنجی (`settings.py`):

- حداقل یک تسک لازم است؛
- `name`، `port`، `strategy` باید وجود داشته باشند؛
- پورت/socks_port باید عدد صحیح در بازه‌ی `1024–65535` باشند؛
- همه‌ی پورت‌های mixed و socks باید یکتا باشند؛
- نام تسک‌ها باید یکتا باشند؛
- `strategy` باید یکی از چهار مقدار باشد؛
- هر آیتم `subscriptions` باید `url` و `name` یکتا داشته باشد؛
- هر آیتم `shadowsocks` باید `server`، `port`، `password` داشته باشد؛
- نام تکراری بین `static_proxies` + `shadowsocks` تولید کانفیگ را متوقف می‌کند.

مثال: افزودن تسک ژاپن روی ۱۰۹۶/۲۰۹۶:

```yaml
  - name: task16-japan2
    port: 1096
    socks_port: 2096
    strategy: url-test
    filter: "(?i)japan|tokyo|osaka"
```

سپس:

```bash
./proxbox-cli setup && ./proxbox-cli restart
./px 16 curl -s https://api.ipify.org
```

### ۶.۶ `shadowsocks:` (میان‌بر اختیاری برای سرورهای خودت)

```yaml
shadowsocks:
  - name: my-ss-server
    server: 1.2.3.4
    port: 8388
    cipher: chacha20-ietf-poly1305   # یا aes-256-gcm
    password: "STRONG-PASSWORD"
    udp: true                         # پیش‌فرض true
```

این‌ها به پروکسی‌های `type: ss` با نام `my-ss-server` تبدیل می‌شوند، به
**همه‌ی گروه‌های تسک** اضافه می‌شوند (لیست `proxies:`) و می‌توانی دستی
انتخابشان کنی:

```bash
./proxbox-cli list -v
./proxbox-cli switch task3-manual my-ss-server
```

> نودهای اشتراک رایگان خودشان Shadowsocks هستند. mihomo نقش `ss-client` محلی
> را دارد؛ نیازی به نصب `shadowsocks-libev` روی سرور نداری.

### ۶.۷ `static_proxies:` (دیکشنری کامل mihomo، اختیاری)

هر پروتکلی که mihomo پشتیبانی می‌کند (`ss`، `vmess`، `vless`، `trojan`،
`hysteria2`، …). مثال:

```yaml
static_proxies:
  - name: my-vless
    type: vless
    server: 5.6.7.8
    port: 443
    uuid: "00000000-0000-0000-0000-000000000000"
    tls: true
    servername: example.com
```

این‌ها هم مثل آیتم‌های `shadowsocks` به همه‌ی گروه‌ها اضافه می‌شوند.

---

## ۷) پورت‌ها، لیسنرها و استراتژی‌ها

### mixed در برابر socks

| لیسنر | پورت‌ها در این اسنپ‌شات | پروتکل‌ها | مناسب برای |
|---|---|---|---|
| `mixed` | 1081–1095 | SOCKS5 + HTTP CONNECT | proxychains4 (`px`)، `curl -x`، مرورگرها |
| `socks` | 2081–2095 | SOCKS5 (UDP فعال) | `sx`، `ALL_PROXY`، `curl --socks5-hostname` |

هر دو روی `general.listen` (پیش‌فرض `127.0.0.1`) bind می‌شوند. لیسنرهای mihomo
با `proxy: <group>` پیکربندی می‌شوند تا به یک گروه قفل شوند.

### استراتژی‌ها

| استراتژی | رفتار | سوییچ دستی؟ | کاربرد |
|---|---|---|---|
| `url-test` | سریع‌ترین نود **زنده** منطبق با فیلتر را انتخاب می‌کند؛ هر `health_check_interval` دوباره تست می‌کند | خیر | تسک‌های منطقه‌ای معمول |
| `select` | یک نود انتخاب‌شده را تا تغییر دستی نگه می‌دارد | بله (`switch`، `pick`) | وقتی خروجی مشخص می‌خواهی |
| `fallback` | اولین نود زنده به‌ترتیب لیست را استفاده می‌کند | خیر | لیست اولویت‌دار |
| `load-balance` | اتصال‌های جدید را بین نودها پخش می‌کند (`lb_strategy`) | خیر | IPهای چرخشی زیاد |

گروه‌های `url-test` سیاست پرسرعت‌ترین را دنبال می‌کنند: `tolerance: 0`،
`lazy: false` و `expected-status: 204`؛ یعنی در هر بازه‌ی سلامت به نود زنده با
کمترین ms سوییچ می‌کنند. `fallback` و `load-balance` همان URL/بازه را دارند.

### فیلترها

فیلترها regexهایی روی نام نودهای اشتراک‌اند. مثال‌های کانفیگ فعلی:

```yaml
filter: "(?i)japan|tokyo|osaka|inzai"
filter: "(?i)united states|usa|atlanta|reston|miami|chicago|los angeles|new york"
filter: ""          # همه‌ی نودها
```

فیلتری که چیزی مطابقت ندهد گروه خالی تولید می‌کند؛ آن‌وقت mihomo نود قابل
استفاده‌ای برای آن تسک ندارد.

---

## ۸) منابع، Shadowsocks و کش

### مسیر دانلود (چرا نه HTTP در mihomo؟)

کلاینت Go TLS در mihomo روی این هاست پشت Cloudflare به‌طور متناوب شکست می‌خورد
(`TLS handshake timeout`)، در حالی که پایتون/curl کار می‌کرد. بنابراین:

- `fetcher.refresh_sources()` هر منبع را با `urllib` و UA مرورگری پیکربندی‌شده
  (و fallback به میرور) دانلود می‌کند؛
- بدنه به دیکشنری‌های پروکسی mihomo پارس می‌شود؛
- نتیجه به‌صورت اتمیک در `runtime/providers/<name>.yaml` به شکل لیست
  `proxies:` سبک کلش نوشته می‌شود؛
- `runtime/config.yaml` هر provider را با `type: file` به همان فایل اشاره می‌دهد.

این روش یک **کش آخرین‌وضعیت‌سالم** هم نگه می‌دارد: اگر رفرش شکست بخورد، فایل
قبلی می‌ماند.

### پارس کردن

`fetcher.body_to_proxies()` این‌ها را پشتیبانی می‌کند:

1. **YAML کلش**: اگر بدنه به دیکشنری با لیست `proxies` پارس شود، مستقیم استفاده
   می‌شود (هر پروتکلی).
2. **لیست `ss://` به‌صورت base64/ساده**: دیکود و به‌صورت SIP002
   (`ss://BASE64(method:password)@host:port#name`) پارس می‌شود و به این شکل
   تبدیل می‌گردد:
   ```yaml
   - name: ...
     type: ss
     server: ...
     port: 8388
     cipher: ...
     password: ...
     udp: true
   ```

`exclude_filter` روی نام نودها اعمال می‌شود. نام‌های تکراری داخل یک provider با
`-dupN` بازنام‌گذاری می‌شوند چون mihomo نام تکراری را دوست ندارد.

### رفتار رفرش

| فرمان | کاری که می‌کند |
|---|---|
| `./proxbox-cli setup` | رفرش همه‌ی منابع (در شکست کش قبلی می‌ماند) + تولید دوباره‌ی همه‌چیز |
| `./proxbox-cli update` | رفرش همه‌ی منابع + رفرش providerها + انتخاب خودکار گروه‌های select |
| `./proxbox-cli sources` | نمایش URL منبع، بازه، مسیر کش، تعداد نود کش‌شده |
| `./proxbox-cli list-sources` | واکشی اولین منبع در دسترس و چاپ پیش‌نمایش نودها |

`update` اول `PUT /providers/proxies/<name>` را امتحان می‌کند (mihomo فایل محلی
را دوباره می‌خواند؛ انتخاب‌ها حفظ می‌شوند). اگر شکست بخورد به ریلود کامل
`PUT /configs?force=true&path=...` برمی‌گردد که گروه‌های select را ریست می‌کند؛
انتخاب خودکار بعدی آن‌ها را ترمیم می‌کند.

---

## ۹) آپدیت خودکار (کران)

`./proxbox-cli autoupdate --install` **دو** خط کران‌تاب کاربر اضافه می‌کند:

```
*/30 * * * * cd ~/proxbox && flock -n .../runtime/autoupdate.lock \
  ./proxbox-cli update --quiet >>logs/autoupdate.log 2>&1 # proxbox-autoupdate
*/2  * * * * cd ~/proxbox && flock -n .../runtime/watchdog.lock \
  ./proxbox-cli maintain --quiet >>logs/watchdog.log 2>&1 # proxbox-watchdog
```

- مقدار `*/N` رفرش برابر `min(interval_seconds همه‌ی منابع) // 60` است، با سقف ۵۹.
- مقدار `*/M` watchdog برابر `fastest.watchdog_minutes` (پیش‌فرض ۲) است و بین
  رفرش‌های اشتراک، سرورهای مرده/کند را جایگزین می‌کند.
- `flock -n` از اجرای هم‌زمان جلوگیری می‌کند.
- خط برای کاربری نصب می‌شود که فرمان را اجرا کرده (root اگر `sudo`).
- لاگ‌ها: `logs/autoupdate.log` و `logs/watchdog.log`.
- حذف: `./proxbox-cli autoupdate --remove`.
- وضعیت: `./proxbox-cli autoupdate`.
- رد کردن هنگام نصب: `./install.sh --no-autoupdate`.

کران‌جاب نیازی به root ندارد: فایل YAML پرووایدر (متعلق به کاربر پروژه) را
می‌نویسد و REST API لوپ‌بک را صدا می‌زند.

---

## ۱۰) میان‌برهای کاربر

### `./px` — proxychains4

ترتیب تشخیص آرگومان اول:

1. فایل دقیق `runtime/proxychains/<key>.conf`؛
2. تطبیق در `runtime/tasks.tsv` بر اساس نام، پورت mixed یا پورت socks؛
3. ایندکس عددی (از ۱) در جدول تسک‌ها.

سپس اجرا می‌کند:

```bash
exec proxychains4 -f runtime/proxychains/<task>.conf <command...>
```

مثال‌ها:

```bash
./px -l
./px 1 curl -s https://api.ipify.org
./px 4 git clone https://github.com/org/repo.git
./px task13-rotate wget https://example.com/file.zip
./px 1085 ssh user@host
```

محدودیت‌های proxychains4 (مستقل از ProxBox):

1. فقط برنامه‌های **داینامیک** را رهگیری می‌کند؛ باینری‌های استاتیک Go نه؛
2. UDP ندارد؛ DNS از طریق پروکسی روی TCP حل می‌شود (`proxy_dns`)؛
3. وقتی برنامه گزینه‌ی پروکسی بومی دارد، آن را ترجیح بده.

### `./sx` — محیط SOCKS5

همان ترتیب تشخیص آرگومان. ستون‌های mixed و socks را از `runtime/tasks.tsv`
می‌خواند، اگر پورت socks در دسترس باشد از آن (وگرنه از پورت mixed) استفاده
می‌کند، سپس این‌ها را export می‌کند:

```bash
ALL_PROXY=socks5h://127.0.0.1:<port>
HTTP_PROXY=socks5h://127.0.0.1:<port>
HTTPS_PROXY=socks5h://127.0.0.1:<port>
SOCKS_PROXY=socks5h://127.0.0.1:<port>
NO_PROXY=localhost,127.0.0.1,::1,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16
```

و فرمان را `exec` می‌کند. برای باینری‌های استاتیک و ابزارهای `*_PROXY`-آشنا
استفاده کن.

### `aliases.sh` و رَپِرهای تولیدشده

```bash
source ./aliases.sh
```

توابع `px1..px15`، `sx1..sx15`، `px`، `sx`، `pxip`، `pxlist` را تعریف می‌کند و
`bin/aliases` و ریشه‌ی پروژه را به `PATH` اضافه می‌کند. توابع تولیدی:

```bash
px5()  { "$PROXBOX_ROOT/px" 'task5-japan' "$@"; }
sx5()  { "$PROXBOX_ROOT/sx" 'task5-japan' "$@"; }
```

فایل‌های `bin/aliases/pxN` و `bin/aliases/sxN` رَپِرهای اجرایی مستقل‌اند که ریشه‌ی
پروژه را از محل خودشان حساب می‌کنند، پس از هر cwd کار می‌کنند.

### مثال‌های مستقیم SOCKS / HTTP

```bash
curl --socks5-hostname 127.0.0.1:2081 https://api.ipify.org
curl -x socks5h://127.0.0.1:2081 https://api.ipify.org
curl -x http://127.0.0.1:1081 https://api.ipify.org
git -c http.proxy=socks5h://127.0.0.1:2081 clone https://github.com/org/repo.git
```

---

## ۱۱) مرجع فرمان‌های CLI

برای راهنمای کامل داخلی `./proxbox-cli -h` را بزن (شامل جدول پویای تسک‌ها و
مرجع کامل تنظیمات). جزئیات هر فرمان: `./proxbox-cli <command> -h`.

| فرمان | آرگومان‌ها | رفتار |
|---|---|---|
| `setup` | — | رفرش منابع + تولید دوباره‌ی فایل‌های runtime |
| `start` | — | شروع mihomo، انتظار برای پورت‌ها، انتخاب خودکار گروه‌های select |
| `stop` | — | توقف mihomo |
| `restart` | — | توقف + شروع |
| `status` | — | حالت سرویس، باینری، وضعیت هر پورت mixed/socks |
| `list` | `-v` | گروه‌ها، نود فعلی، تعداد نود؛ `-v` همه‌ی نودها را لیست می‌کند |
| `switch` | `<group> <node>` | سوییچ دستی در گروه `select` |
| `pick` | `[task] [--regex R]` | سریع‌ترین نود زنده؛ اگر تاریخچه خالی باشد تست گروه را اجرا می‌کند |
| `fastest` (`top`) | `[-n N] [--regex R] [--refresh] [--task T] [--pick T] [--index K] [--best-all]` | رتبه‌بندی سرورها بر اساس ms (کمترین اول)، نمایش و انتخاب تعاملی برای یک کانفیگ؛ خروجی `runtime/fastest.txt/yaml` |
| `maintain` (`watchdog`) | `[--refresh] [--all] [--dry-run] [--quiet] [--json]` | اجرای فوری سیاست پرسرعت‌ترین: جایگزینی نود مرده در select و تست دوباره‌ی url-test/fallback |
| `update` | `--quiet` | رفرش منابع، رفرش providerها، انتخاب دوباره‌ی سریع‌ترین نودهای زنده |
| `autoupdate` | `--install` / `--remove` | مدیریت هر دو کران‌جاب (رفرش منابع + watchdog سریع‌ترین؛ بدون فلگ = وضعیت) |
| `sources` | — | منابع، بازه‌ها، فایل‌های کش، تعداد نودها |
| `test` | `--skip-direct` | IP خروجی هر تسک + IP مستقیم (۲ تلاش برای هر URL) |
| `run` | `<task> -- <cmd...>` | proxychains4 برای یک تسک (name/port/index) |
| `list-sources` | — | واکشی اولین منبع و پیش‌نمایش نام نودها |
| `doctor` | — | چک کامل سلامت؛ در خطای بحرانی با کد ۱ خارج می‌شود |
| `where` | — | چاپ مسیرهای مهم |

گزینه‌های سراسری: `-h/--help`، `--version`، `--settings <path>`.

رفتار خروج: `doctor`، چک‌های مستقل `test`، `switch`، `pick`، `update` وضعیت
`[OK]/[!!]/[XX]` چاپ می‌کنند و در شکست کد غیرصفر برمی‌گردانند. `run` دستور هدف
را `exec` می‌کند، پس کد خروجش همان کد خروج هدف است.

---

## ۱۲) فرمت‌های runtime تولیدشده

### `runtime/config.yaml`

کلیدهای سطح بالا که `configgen.build_mihomo_config()` تولید می‌کند:

```yaml
mode: rule
log-level: info
allow-lan: false
external-controller: 127.0.0.1:9090
secret: proxbox-change-me
proxy-providers:
  shadowmere:
    type: file
    path: /abs/path/runtime/providers/shadowmere.yaml
    health-check: {enable: true, url: ..., interval: 300, lazy: true, expected-status: 204}
proxy-groups:
  - name: task1-eu
    include-all-providers: true
    filter: "(?i)..."
    type: url-test
    url: https://www.gstatic.com/generate_204
    interval: 300
    tolerance: 0
    lazy: false
  # گونه‌های select / fallback / load-balance
listeners:
  - {name: in-task1-eu,   type: mixed, listen: 127.0.0.1, port: 1081, proxy: task1-eu}
  - {name: socks-task1-eu, type: socks, listen: 127.0.0.1, port: 2081, proxy: task1-eu, udp: true}
rules: [MATCH,DIRECT]
# proxies: [...]  (فقط اگر static_proxies/shadowsocks تنظیم شده باشد)
```

اگر `static_proxies`/`shadowsocks` وجود داشته باشند، نامشان به لیست `proxies:`
هر گروه اضافه می‌شود؛ `include-all-providers: true` نودهای اشتراک را اضافه
می‌کند.

### `runtime/providers/<name>.yaml`

```yaml
proxies:
- name: 🇩🇪 Frankfurt am Main, HE, Germany
  type: ss
  server: 1.2.3.4
  port: 8388
  cipher: aes-256-gcm
  password: "..."
  udp: true
```

### `runtime/proxychains/<task>.conf`

از `templates/proxychains.conf.tmpl` تولید می‌شود:

```
strict_chain
proxy_dns
quiet_mode
remote_dns_subnet 224
tcp_read_time_out 15000
tcp_connect_time_out 8000
localnet 127.0.0.0/255.0.0.0
localnet 10.0.0.0/255.0.0.0
localnet 172.16.0.0/255.240.0.0
localnet 192.168.0.0/255.255.0.0
[ProxyList]
socks5 127.0.0.1 <mixed port>
```

خطوط `localnet` مهم‌اند: ترافیک لوپ‌بک/LAN (مثلاً CLI که با API محلی mihomo حرف
می‌زند) را از تونل بیرون نگه می‌دارند.

### `runtime/tasks.tsv`

```
name	port	socks_port
task1-eu	1081	2081
...
```

توسط `px`/`sx` و `-h` استفاده می‌شود.

### `runtime/aliases.sh` و `bin/aliases/*`

در هر `setup` دوباره تولید می‌شوند. رَپِرهای تولیدشده‌ی قدیمی اول پاک می‌شوند؛
فایل‌های دیگر داخل `bin/` دست نمی‌خورند.

---

## ۱۳) مرجع ماژول‌های پایتون (برای توسعه)

### `paths.py`

لنگرهای مطلق برگرفته از `__file__`:

`PROJECT_ROOT`، `SETTINGS_FILE`، `TEMPLATES_DIR`، `PROXYCHAINS_TMPL`،
`SERVICE_TMPL`، `BIN_DIR`، `MIHOMO_BIN`، `MIHOMO_SHA256`، `RUNTIME_DIR`،
`CONFIG_FILE`، `PROXYCHAINS_DIR`، `PROVIDERS_DIR`، `MIHOMO_PID`، `LOGS_DIR`،
`MIHOMO_LOG`، `ALIASES_DIR`، `TASKS_FILE`، `ALIASES_SH`، `SERVICE_NAME`،
`SERVICE_FILE`، `ensure_dirs()`.

اول یک فایل تولیدی جدید را این‌جا اضافه کن، بعد در `configgen.py` استفاده کن.

### `settings.py`

- `DEFAULTS` — پیش‌فرض‌های کامل.
- `load_settings(path=None)` — خواندن YAML، ادغام سطحی، اعتبارسنجی.
- `subscription_sources(s)` — لیست نرمال‌شده‌ی دیکشنری منابع؛ `subscription:`
  قدیمی به یک لیست تک‌عضوی با نام `shadowmere` تبدیل می‌شود.
- `SettingsError` — خطاهای اعتبارسنجی رو به کاربر.

### `configgen.py`

- `build_static_proxies(s)` — ادغام `static_proxies` + `shadowsocks`.
- `build_mihomo_config(s)` — تولید دیکشنری mihomo.
- `_write_aliases(s)` — `runtime/aliases.sh` + `bin/aliases/pxN,sxN`.
- `_write_tasks_tsv(s)` — جدول تسک‌ها.
- `generate_configs(settings_path=None)` — نوشتن کانفیگ، فایل‌های proxychains،
  جدول تسک‌ها، aliasها؛ ساخت فایل پرووایدر خالی وقتی نیست.

### `fetcher.py`

- `fetch_text(url, user_agent)` — GET با UA مرورگر.
- `fetch_source(src)` — URL اصلی سپس میرور.
- `fetch_subscription(settings)` — اولین منبع در دسترس.
- `decode_subscription(body)` — base64/ساده → خطوط `ss://`.
- `parse_ss_uri(uri)` — پارسر SIP002.
- `body_to_proxies(body, exclude_filter)` — YAML کلش یا لیست SS → دیکشنری‌های پروکسی.
- `write_provider_file(name, proxies)` — نوشتن اتمیک YAML.
- `refresh_sources(settings)` — دانلود همه، در شکست کش قبلی حفظ می‌شود.
- `source_summary(settings)` — آمار برای `list-sources`/`doctor`.

### `controller.py`

کلاینت نازک `urllib`. متدها:

| متد | اندپوینت |
|---|---|
| `proxies()` | `GET /proxies` |
| `group(name)` | از `/proxies` |
| `switch(group, node)` | `PUT /proxies/<group>` با بدنه‌ی `{"name": node}` |
| `providers()` | `GET /providers/proxies` |
| `provider_info(name)` | `GET /providers/proxies/<name>` |
| `update_provider(name)` | `PUT /providers/proxies/<name>` (تایم‌اوت ۶۰s) |
| `update_all_providers()` | همه به‌جز `default` داخلی را آپدیت می‌کند |
| `reload_config(path)` | `PUT /configs?force=true&path=...` با بدنه‌ی `{"path": path}` |
| `group_delay(group, url, timeout)` | `GET /group/<group>/delay?url=...&timeout=...` |

خطاها (خطای HTTP، عدم دسترسی، تایم‌اوت) به `ControllerError` تبدیل می‌شوند.

### `tester.py`

- `exit_ip(port, listen, timeout=20)` — `requests` از طریق
  `socks5h://listen:port`، ابتدا `https://api.ipify.org` سپس
  `https://checkip.amazonaws.com`، دو تلاش برای هر کدام.
- `direct_ip()` — مستقیم به `checkip.amazonaws.com`.

### `cli.py`

- `build_parser()` argparse را می‌سازد؛ `_help_epilog()` جدول پویای تسک‌ها و
  مرجع کامل تنظیمات را داخل `-h` جای می‌دهد.
- هر فرمان یک تابع `cmd_*` است؛ سیم‌کشی پارسر در پایین فایل است.
- `main()` خطای `SettingsError` و `KeyboardInterrupt` را می‌گیرد.

برای افزودن فرمان:

1. `cmd_foo(args)` را پیاده کن؛
2. در `build_parser()` با `help`، `description`، آرگومان‌ها و
   `set_defaults(func=cmd_foo)` ثبتش کن؛
3. در `-h`، هر دو `PROJECT.*.md` و اسناد آموزش مستندش کن.

---

## ۱۴) جزئیات REST API mihomo که ProxBox استفاده می‌کند

همه‌ی درخواست‌ها `Authorization: Bearer <controller_secret>` می‌فرستند.

- لیست گروه‌ها/پروکسی‌ها: `GET /proxies`
- سوییچ سلکتور: `PUT /proxies/{group}` با JSON `{"name": "<node>"}`
- لیست providerها: `GET /providers/proxies`
- جزئیات provider (نودها، `alive`، `history`): `GET /providers/proxies/{name}`
- رفرش provider (provider فایلی از دیسک دوباره می‌خواند):
  `PUT /providers/proxies/{name}`
- تست همه‌ی نودهای گروه:
  `GET /group/{group}/delay?url=<urlencoded>&timeout=5000`
- ریلود کانفیگ از دیسک:
  `PUT /configs?force=true&path=<absolute path>` با `{"path": "<absolute path>"}`

کنترلر به‌طور پیش‌فرض فقط روی loopback گوش می‌دهد.

---

## ۱۵) دستورهای توسعه

### ۱۵.۱ افزودن تسک / منطقه

1. `settings.yaml` را زیر `tasks:` ویرایش کن؛
2. `port` و `socks_port` یکتا انتخاب کن؛
3. `strategy` و `filter` را انتخاب کن؛
4. `./proxbox-cli setup && ./proxbox-cli restart` را بزن؛
5. بررسی: `./px <index> curl -s https://api.ipify.org`.

### ۱۵.۲ افزودن لیسنر SOCKS-only به تسک موجود

`socks_port: <پورت آزاد>` را اضافه کن و setup/restart را دوباره بزن. `sx`
خودکار از آن استفاده می‌کند؛ `px` همچنان از پورت mixed استفاده می‌کند.

### ۱۵.۳ افزودن سرور Shadowsocks خودت

`shadowsocks:` را پر کن (بخش ۶.۶)، سپس:

```bash
./proxbox-cli setup && ./proxbox-cli restart
./proxbox-cli list -v
./proxbox-cli switch task3-manual my-ss-server
```

### ۱۵.۴ افزودن پروتکل دیگر (VMess/VLESS/Trojan/Hysteria2)

از `static_proxies:` با دیکشنری کامل پروکسی mihomo استفاده کن. در همه‌ی
گروه‌ها ظاهر می‌شود.

### ۱۵.۵ افزودن منبع اشتراک دوم

`subscriptions:` را از کامنت خارج/کامل کن (بخش ۶.۲)، سپس:

```bash
./proxbox-cli setup
./proxbox-cli update
./proxbox-cli sources
```

هر منبع فایل کش خودش را می‌گیرد. بازه‌ی کران برابر کوچک‌ترین بازه‌ی
پیکربندی‌شده می‌شود.

### ۱۵.۶ تغییر پورت‌ها / حذف تسک

بلوک را در `settings.yaml` تغییر بده/حذف کن، سپس `setup && restart`. aliasها
خودکار بازتولید می‌شوند؛ فایل‌های قدیمی `runtime/proxychains/*.conf` توسط
`setup` حذف نمی‌شوند (بی‌ضرر)، اما `runtime/tasks.tsv` و aliasها مجموعه‌ی جدید
را نشان می‌دهند.

### ۱۵.۷ تغییر سکرت API

`general.controller_secret` را ویرایش کن، سپس `setup && restart`. فایل دیگری
تغییر نمی‌خواهد؛ CLI همان فایل تنظیمات را می‌خواند.

### ۱۵.۸ به‌روزرسانی باینری mihomo

```bash
./proxbox-cli stop
# mihomo-linux-amd64-<ver>.gz را از GitHub releases دانلود کن
gunzip -cf mihomo.gz > bin/mihomo && chmod +x bin/mihomo
sha256sum bin/mihomo | awk '{print $1}' > bin/mihomo.sha256
./proxbox-cli start
```

یا `./install.sh --force-download`.

### ۱۵.۹ افزودن مصنوع تولیدی جدید

مسیر را در `paths.py` اضافه کن؛ از `generate_configs()` در `configgen.py`
بنویسش؛ در `-h`، اسناد و انتظارات uninstall ذکرش کن (پوشه یکجا حذف می‌شود).

### ۱۵.۱۰ تغییر رفتار health-check

`general.health_check_url` / `health_check_interval` را تنظیم کن. برای گروه‌های
`url-test`، `fastest.tolerance_ms` (0) و `fastest.lazy` (false) در `configgen.py` ست می‌شوند؛
اگر تنظیم دیگری می‌خواهی همان تابع را تغییر بده.

---

## ۱۶) تست و عیب‌یابی (ران‌بوک)

### بررسی معمول

```bash
./proxbox-cli status
./proxbox-cli list
./proxbox-cli test
./proxbox-cli doctor
./proxbox-cli sources
./proxbox-cli autoupdate
./px 1 curl -s https://api.ipify.org
./sx 1 curl -s https://api.ipify.org
```

### مشکلات رایج

| نشانه | علت / راه‌حل |
|---|---|
| `error: no valid proxy found in config` از proxychains | `proxychains4` را بدون `-f` اجرا کرده‌ای؛ از `./px` استفاده کن یا کانفیگ پروژه را بده |
| پورت‌ها گوش نمی‌دهند | `./proxbox-cli status`؛ `journalctl -u proxbox -e` یا `logs/mihomo.log`؛ YAML/پورت‌ها را چک کن |
| همه‌ی تست‌ها FAILED | ممکن است سرور برای نودهای عمومی بلاک باشد؛ فیلترها را عوض کن یا از `static_proxies` استفاده کن |
| یک تسک `select` با TLS EOF / timeout شکست می‌خورد | نود انتخاب‌شده مرده: `./proxbox-cli pick <task>` |
| `test` چند FAILED نشان می‌دهد | برای نودهای رایگان عادی است؛ دوباره بزن؛ url-test بعد از health-check می‌چرخد |
| provider صفر نود دارد | `./proxbox-cli update`؛ اگر دانلود شکست بخورد کش قبلی می‌ماند؛ شبکه/Cloudflare را چک کن |
| `doctor`: subscription unreachable | `subscription.url`/`user_agent` را چک کن؛ `list-sources` را امتحان کن |
| رفرش provider شکست می‌خورد (`503`، timeout) | `update` به ریلود کامل کانفیگ برمی‌گردد؛ `journalctl` را چک کن |
| `sx`: unknown task | `./px -l` / `./sx -l`؛ بعد از ویرایش تسک‌ها `setup` بزن |
| `sx` به‌جای socks از mixed استفاده می‌کند | پورت socks هنوز گوش نمی‌دهد؛ restart کن یا منتظر start بمان |
| سرویس systemd بالا نمی‌آید | `journalctl -u proxbox -e`؛ جابه‌جایی پوشه نیاز به نصب دوباره دارد |
| autoupdate اجرا نمی‌شود | `./proxbox-cli autoupdate`؛ `logs/autoupdate.log`؛ cron فعال است؟ |
| ابزار استاتیک Go پروکسی را نادیده می‌گیرد | از `sx` یا گزینه‌ی `--proxy` خود ابزار استفاده کن |
| برنامه‌ی UDP-محور کار نمی‌کند | proxychains UDP ندارد؛ از SOCKS5 بومی با `sx` استفاده کن |

### لاگ‌ها

- systemd: `journalctl -u proxbox -e` / `journalctl -u proxbox -f`
- حالت پس‌زمینه: `logs/mihomo.log`
- آپدیت خودکار: `logs/autoupdate.log`

---

## ۱۷) امنیت و محدودیت‌ها

- نودهای اشتراک **عمومی** هستند: اپراتور نود می‌تواند ترافیک را ببیند/لاگ کند.
  هرگز رمز، بانک یا لاگین حساس را از آن‌ها رد نکن. برای کار حساس از
  `shadowsocks:`/`static_proxies:` با سرور خودت استفاده کن.
- همه‌ی لیسنرها به‌طور پیش‌فرض روی `127.0.0.1` bind می‌شوند. `allow-lan`/`0.0.0.0`
  را فقط اگر فایروال را می‌فهمی ست کن.
- `controller_secret` را عوض کن.
- REST API فقط loopback است اما باز هم احراز هویت دارد.
- proxychains4 نمی‌تواند باینری استاتیک را پروکسی کند و UDP ندارد.
- نودهای رایگان مدام می‌میرند؛ `url-test` + `pick` + رفرش دوره‌ای این را کم
  می‌کنند.
- آدرس میرور در این اسنپ‌شات غیرقابل‌اعتماد است؛ آدرس اصلی کار می‌کند.
- بازه‌ی کران حتی اگر بازه‌ی بزرگ‌تری تنظیم کنی روی ۵۹ دقیقه سقف دارد (محدودیت
  `*/N` در cron)؛ برای بازه‌های بزرگ‌تر `update` را دستی بزن یا عبارت کران را
  عوض کن.

---

## ۱۸) پشتیبان‌گیری، ارتقا و بازگشت

- پشتیبان: `settings.yaml` + `docs/` + `bin/mihomo.sha256` را کپی کن (یا کل
  پوشه). `runtime/` بازتولیدشدنی است؛ `venv/` دورانداختنی.
- ارتقای کد: `proxbox/`، `templates/`، `px`، `sx`، `aliases.sh`،
  `proxbox-cli`، `install.sh`، `uninstall.sh` را جایگزین کن؛ `./proxbox-cli setup`
  و restart بزن. `settings.yaml` را نگه دار.
- بازگشت: پوشه‌ی قبلی را برگردان و `setup && restart`.
- جابه‌جایی پوشه: یونیت systemd مسیرهای مطلق دارد. در محل قدیمی
  `sudo ./uninstall.sh --yes` (یا حذف دستی یونیت) و در محل جدید
  `sudo ./install.sh`.

---

## ۱۹) برگه‌ی تقلب فرمان‌ها

```bash
# چرخه‌ی عمر
./proxbox-cli setup && ./proxbox-cli restart
./proxbox-cli status / list / test / doctor
./proxbox-cli sources / update / autoupdate

# انتخاب نود زنده
./proxbox-cli pick
./proxbox-cli pick task15-us-manual

# استفاده
./px 1 curl -s https://api.ipify.org
./sx 1 curl -s https://api.ipify.org
./px 13 curl -s https://api.ipify.org     # IPهای چرخشی
source ./aliases.sh && px5 curl -s https://api.ipify.org

# SOCKS / HTTP مستقیم
curl --socks5-hostname 127.0.0.1:2085 https://api.ipify.org
curl -x http://127.0.0.1:1085 https://api.ipify.org

# توسعه
#   settings.yaml را ویرایش کن -> tasks / subscriptions / shadowsocks / static_proxies
#   ./proxbox-cli setup && ./proxbox-cli restart
```

---

*پایان `docs/PROJECT.fa.md`. نسخه‌ی انگلیسی: `docs/PROJECT.en.md`.*
