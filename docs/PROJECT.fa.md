# ProxBox — مرجع کامل پروژه (فارسی)

> این یک سند مستقل است. هر چیزی که برای فهمیدن، اجرا، توسعه و تغییر پروژه لازم
> است این‌جاست. نسخه‌ی انگلیسی همین سند: `docs/PROJECT.en.md`.
>
> نسخه‌ی این اسنپ‌شات: **v1.1.0** · ریشه‌ی پروژه: همان‌جایی که استخراج می‌کنید (مثلاً `~/proxbox`)
> (همه‌ی مسیرهای زیر نسبت به ریشه‌ی پروژه‌اند مگر اینکه مطلق نوشته شده باشند.)

---

## ۱) ProxBox چیست؟

ProxBox یک **کلاینت پروکسی خودکفا** برای سرور لینوکسی است که این اجزا را با هم
ترکیب می‌کند:

- **mihomo** (هسته‌ی Clash.Meta، باینری همراه پروژه) به‌عنوان موتور پروکسی؛
- یک یا چند **منبع اشتراک** (لیست base64 از `ss://` یا YAML کلش) که با پایتون
  دانلود و به‌صورت محلی کش می‌شود؛
- **۱۷ تسک آماده‌ی کشوری/کاری + ۱۷ کانفیگ پروتکلی + لایه‌های اختیاری**: هر تسک =
  یک لیسنر mixed (SOCKS5 + HTTP) + یک لیسنر SOCKS5-only + یک گروه پروکسی mihomo؛
  کانفیگ‌های `proto-*` هر پروتکل (از جمله Reality مقاوم به DPI) هم جداگانه پورت
  و ms دارند؛
- رَپِرهای **proxychains4** (`./px`، `./proxbox-cli run`، aliasهای تولیدشده)؛
- رَپِرهای محیط **SOCKS5** (`./sx`، aliasهای تولیدشده)؛
- **دستورهای جهانی** (`proxychains4`، `px`، `sx`، `proxbox` و ...) که از هر
  پوشه‌ای کار می‌کنند، از جمله `~/proxybox/proxychains4`؛
- **سرعت (ms)** در همه‌ی نماهای کانفیگ (`configs`، `status`، `list`،
  `sources`، `px -l`، `sx -l`)؛
- **بروزرسان خودکار** (`./update.sh`، `./install.sh --update`،
  `proxbox-cli upgrade`) با حفظ `settings.yaml`؛
- **کشف رایگان Shadowsocks / V2Ray** (`proxbox-cli discover` و پنل وب) که منابع
  عمومی را با TCP تست می‌کند و سریع‌ترین سرورهای `<=650ms` را ذخیره می‌کند؛
- **حذف خودکار نودهای مرده / `>650ms`** (`proxbox-cli prune` و اجرای خودکار پس
  از رفرش/فرمان/تست سلامت)؛
- **فیلتر سرورهای مرده در پنل** (ردیف‌های `dead` به‌صورت پیش‌فرض پنهان‌اند و با
  یک تیک قابل نمایش‌اند)؛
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
5. منابع حتی وقتی کلاینت Go TLS در mihomo نمی‌تواند به میزبان‌های اشتراک وصل
   شود، خودکار آپدیت می‌شوند.

### اهداف غیرهدف

- احراز هویت روی لیسنرهای عمومی پروکسی (پیش‌فرض روی `0.0.0.0` bind
  می‌شوند؛ با فایروال محدودشان کنید).
- رابط گرافیکی.
- تضمین سرعت/پایداری نودهای عمومی رایگان — چنین تضمینی وجود ندارد.
- دور زدن محدودیت‌های proxychains4 (باینری‌های استاتیک / UDP).

---

## ۲) وضعیت فعلی استقرار

| مورد | مقدار |
|---|---|
| نسخه | `1.1.0` (`proxbox/__init__.py`) |
| حالت سرویس | یونیت systemd `/etc/systemd/system/proxbox.service` (فعال) |
| کاربر یونیت | کاربری که با sudo نصب کرده (اکنون `root`) |
| باینری mihomo | `bin/mihomo` — Mihomo Meta v1.19.34 linux amd64 |
| کنترلر | `127.0.0.1:9090`، سکرت `proxbox-change-me` |
| اشتراک | بیست‌وشش منبع رایگان در `subscriptions:` (Shadowmere، aiboboxx، ripaojiedian، peasoft، anaer، chengaopan، aliilapro، ermaozi، freefq، pawdroid، mahdibland-v2ray، mahdibland-ss، auto-proxy + استخرهای HTTP/SOCKS/mixed/privoxy/burp/PAC) |
| کش provider | `runtime/providers/<source>.yaml` + `proto-*.yaml` (حدود ۷۵۰ نود در پروتکل‌ها) |
| تسک‌ها | ۱۷ تسک کشوری/کاری (`1081–1097` / `2081–2097`) + ۱۷ کانفیگ پروتکلی (`1101–1117` / `2101–2117`) |
| لایه‌ها | Tor / تونل DNS / V2Ray (`auto`؛ مستقل `1151, 1153, 1154` / `2151, 2153, 2154`، ترکیبی `+100/+300/+400`) |
| حذف خودکار | نودهای مرده/تایم‌اوت/`>650ms` بعد از رفرش/اجرا/تست سلامت حذف می‌شوند (`prune.enabled: true`) |
| کشف رایگان | منابع عمومی Shadowsocks / V2Ray با TCP تست می‌شوند، سقف **650ms**، پیش‌فرض ۱۲ سرور برای هر خانواده |
| seed آفلاین | `seeds/providers/*.yaml` (محلی و git-ignored؛ ساخته‌شده با `seed --export`) برای `install.sh --offline` / `setup --offline` |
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
| ۱۶ | `task16-reality` | 1096 | 2096 | url-test | `proto-reality` (VLESS + XTLS-Reality) |
| ۱۷ | `task17-hysteria2` | 1097 | 2097 | url-test | `proto-hysteria2` (QUIC/UDP) |

کانفیگ‌های پروتکلی مستقل (همه `url-test`): `proto-reality` 1101/2101،
`proto-vless` 1102/2102، `proto-hysteria2` 1103/2103، `proto-vmess` 1104/2104،
`proto-trojan` 1105/2105، `proto-ss` 1106/2106، `proto-anytls` 1107/2107،
`proto-tuic` 1108/2108، `proto-privoxy` 1109/2109، `proto-burp` 1110/2110،
`proto-quic` 1111/2111، `proto-pac` 1112/2112، `proto-http` 1113/2113،
`proto-socks5` 1114/2114، `proto-v2ray` 1115/2115، `proto-socks` 1116/2116،
`proto-mixed` 1117/2117. اگر لایه‌ای در دسترس باشد، هر تسک و هر کانفیگ پروتکلی
یک دوقلوی `<name>-via-<layer>` هم می‌گیرد (بخش ۶.۵د).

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
           mixed 0.0.0.0:<port>       -> گروه   (IP سرور + 127.0.0.1)
           socks 0.0.0.0:<socks_port> -> گروه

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

کشف / حذف خودکار (اختیاری)
    ├── ./proxbox-cli discover --apply -> تست <=650ms SS/V2Ray -> بلوک discovered:
    └── ./proxbox-cli prune            -> حذف مرده/>650ms -> بازسازی proto-* + reload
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
├── install.sh                 ← نصب‌کننده/بازساز کامل
├── update.sh                  ← بروزرسان خودکار: git pull + install.sh --refresh
├── web.sh                     ← رَپِر پنل وب Django (:8009)
├── proxychains4               ← رَپِر جهانی: مسیر نسبی -f را حل می‌کند
├── uninstall.sh               ← حذف شیم‌های جهانی + توقف + حذف یونیت/کران + حذف پوشه
├── requirements.txt           ← requests، PyYAML، PySocks، Django (فقط venv)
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
│   ├── fetcher.py             ← دانلود/پارس/کش منابع + providerهای proto-*
│   ├── protocols.py           ← پارسر لینک‌های اشتراک (ss/vmess/vless/reality/…)
│   ├── fastest.py             ← سیاست سریع‌ترین سرور، سقف سخت 650ms، رتبه‌بندی
│   ├── discovery.py           ← کشف رایگان Shadowsocks/V2Ray + نویسنده‌ی بلوک discovered:
│   ├── prune.py               ← حذف خودکار نودهای مرده/تایم‌اوت/>650ms
│   ├── controller.py          ← کلاینت REST API mihomo
│   ├── views.py               ← نمای مشترک کانفیگ: نود فعلی + سرعت (ms)
│   ├── updater.py             ← موتور بروزرسانی خودکار (git pull + نصب مجدد)
│   ├── tester.py              ← تست IP خروجی / IP مستقیم + ms
│   └── cli.py                 ← فرمان‌های argparse و پیاده‌سازی‌شان
├── templates/
│   ├── proxychains.conf.tmpl  ← متغیرها: ${CONF_PATH}، ${LISTEN}، ${PORT}
│   └── proxbox.service.tmpl   ← متغیرها: ${SERVICE_USER}، ${PROJECT_DIR}، ...
├── web/                       ← پنل وب Django (بدون دیتابیس، stateless)
│   ├── manage.py
│   ├── proxbox_web/           ← settings/urls/wsgi/asgi جنگو
│   └── dashboard/             ← ویوها، API و قالب فارسی RTL
├── bin/
│   ├── mihomo                 ← هسته‌ی همراه (amd64؛ arm64 هنگام نصب دانلود می‌شود)
│   ├── mihomo.sha256          ← sha256 برای install.sh
│   └── aliases/               ← px1..pxN و sx1..sxN تولیدشده
├── seeds/providers/           ← کش آفلاین محلی (git-ignored؛ ساخته‌شده با seed --export)
├── runtime/                   ← تولیدی، ویرایش نکن
│   ├── config.yaml
│   ├── providers/<name>.yaml  ← کش هر منبع
│   ├── providers/proto-*.yaml ← تجمیع هر پروتکل (شامل reality)
│   ├── proxychains/<task>.conf
│   ├── configs.tsv / configs.json  ← نود فعلی + سرعت (ms) هر task
│   ├── fastest.txt / fastest.yaml  ← سریع‌ترین سرورها، کمترین ms اول
│   ├── tasks.tsv
│   ├── aliases.sh
│   ├── discovered/             ← وضعیت/نتیجه‌ی کشف
│   ├── layers/                 ← لاگ و pid فرآیندهای لایه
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
| خطوط کران‌تاب `# proxbox-autoupdate` / `# proxbox-watchdog` | `install.sh` / `proxbox-cli autoupdate --install` | `uninstall.sh` / `--remove` |
| دستورهای جهانی در `/usr/local/bin` یا `~/.local/bin` | `install.sh` | `uninstall.sh` / `--shims-only` |
| سیم‌لینک‌های سازگاری `~/proxbox` و `~/proxybox` | `install.sh` | `uninstall.sh` |
| بلوک نشان‌دار PATH برای `~/.local/bin` (فقط وقتی sudo نیست) | `install.sh` | `uninstall.sh` |

دستورهای جهانی عبارت‌اند از `proxychains4`، `px`، `sx`، `proxbox`،
`proxbox-update`، `proxbox-web` و `opx`. با `--no-global` هیچ‌کدام نصب نمی‌شوند.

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
| `--no-autoupdate` | کران‌جاب‌های رفرش/watchdog نصب نشوند |
| `--no-global` | دستورهای جهانی/سیم‌لینک‌ها نصب نشوند |
| `--shims-only` | فقط دستورهای جهانی را (دوباره) نصب کن |
| `--refresh` | همین نسخه را بازسازی کن (بدون git pull) |
| `--update` | به `update.sh` واگذار کن (git pull + بازسازی) |
| `--check-update` | فقط گزارش (exit 2 = بروزرسانی موجود است) |
| `--force-download` | باینری mihomo دوباره دانلود شود |

نصب‌کننده به‌ترتیب این کارها را انجام می‌دهد:

1. بررسی معماری و اعتبارسنجی sha256 باینری `bin/mihomo` (در صورت نیاز
   `mihomo-linux-<arch>-<ver>.gz` را دانلود می‌کند)؛
2. ساخت `venv/` ایزوله و `pip install -r requirements.txt` داخل آن؛
3. `apt install proxychains4` اگر نبود؛
4. `./proxbox-cli setup` (دانلود منابع + تولید `runtime/` + اسنپ‌شات
   `configs.tsv/json` شامل ms)؛
5. لینک دستورهای جهانی + سیم‌لینک‌های `~/proxbox` و `~/proxybox`؛
6. `./proxbox-cli autoupdate --install` (کران‌جاب‌های کاربر)؛
7. تولید/نصب یونیت systemd (فقط root)؛
8. شروع + تست دود + `doctor`.

### بروزرسانی / بازسازی

```bash
./update.sh                 # git pull + install.sh --refresh + restart
./update.sh --check         # فقط گزارش (exit 2 = بروزرسانی موجود است)
./update.sh --stash         # stash تغییرات محلی، بروزرسانی، بازگردانی
./install.sh --update       # همان بروزرسان از داخل نصب‌کننده
./install.sh --refresh      # بازسازی همین نسخه (بدون git pull)
./proxbox-cli upgrade --check
```

`settings.yaml` و `runtime/providers/` حفظ می‌شوند. موتور بروزرسانی فقط
fast-forward می‌کند و بدون `--stash` به working tree تغییریافته دست نمی‌زند.

### استفاده از هر پوشه‌ای (دستورهای جهانی)

```bash
proxychains4 -f runtime/proxychains/task1-eu.conf curl -s https://api.ipify.org
proxychains4 -f task1-eu.conf curl -s https://api.ipify.org
proxychains4 --task task1-eu curl -s https://api.ipify.org
~/proxybox/proxychains4 -f runtime/proxychains/task1-eu.conf curl -s ...
proxychains4 --help-tasks
px 1 curl -s https://api.ipify.org
proxbox configs
```

رَپِر مسیر نسبی `-f` را نسبت به ریشه‌ی پروژه حل می‌کند و بعد باینری واقعی
(`/usr/bin/proxychains4` به‌صورت پیش‌فرض) را `exec` می‌کند. با
`PROXYBOX_PROXYCHAINS_BIN` / `PROXYBOX_ROOT` می‌توانید override کنید.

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

دستورهای جهانی/سیم‌لینک‌ها و بلوک نشان‌دار PATH را حذف می‌کند، یونیت را
غیرفعال/حذف می‌کند، mihomo پس‌زمینه را متوقف می‌کند، خطوط کران‌تاب کاربر جاری
را برمی‌دارد و سپس کل پوشه‌ی پروژه را پاک می‌کند. `--shims-only` فقط
دستورهای جهانی را حذف می‌کند و به پروژه کاری ندارد.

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
| `user_agent` | str | UA کروم ۱۲۶ | به‌عنوان UA فرستاده می‌شود؛ بعضی منابع عمومی بدون UA مرورگری ۴۰۳ می‌دهند |
| `interval_seconds` | int | `1800` | بازه‌ی رفرش؛ در گام کران استفاده می‌شود (بخش ۹) |
| `exclude_filter` | str | `""` (فایل settings از `(?i)iran\|tehran` استفاده می‌کند) | regex؛ نام نودهای منطبق حذف می‌شوند |

نکته‌ی مهم: اسلش انتهایی در URL فعلی از ریدایرکت ۳۰۱ میزبان بالادستی جلوگیری
می‌کند و دانلود را پایدارتر کرده است.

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
- هر گروه تسک providerهایش را صریح در `use:` فهرست می‌کند (بدون
  `include-all-providers`)، پس provider بلااستفاده یا تکراری وارد گروه نمی‌شود.
- گام کران از **کوچک‌ترین** `interval_seconds` بین همه‌ی منابع استفاده می‌کند.
- فیلدهای اختیاری هر آیتم: `mirror_url`، `user_agent`، `protocols` (فیلتر نوع
  لینک مثل `[vless, trojan]`)، `max_nodes` (سقف بعد از توزیع بین پروتکل‌ها) و
  `enabled: false` برای رد موقت منبع.

### ۶.۳ `general:`

| فیلد | نوع | پیش‌فرض | معنی |
|---|---|---|---|
| `listen` | str | `0.0.0.0` | آدرس bind همه‌ی لیسنرهای پروکسی (IP سرور + loopback)؛ برای فقط loopback مقدار `127.0.0.1` |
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
| `max_delay_ms` | int | `650` | سرورهای کندتر از این مقدار نادیده گرفته شوند؛ مقدار بالای ۶۵۰ به سقف سخت **650ms** محدود می‌شود |
| `replace_slower` | bool | `true` | جایگزینی نود زنده ولی خیلی کند در گروه‌های `select` |
| `slower_margin_ms` | int | `50` | حداقل بهبود لازم برای جایگزینی یک نود زنده |
| `watchdog_minutes` | int | `2` | بازه‌ی کران برای جایگزینی سرور مرده/کند |

### ۶.۴ب `prune:` و `discovery:` — حذف خودکار و کشف رایگان

| فیلد | نوع | پیش‌فرض | معنی |
|---|---|---|---|
| `prune.enabled` | bool | `true` | حذف نودهای قطعی مرده/تایم‌اوت/`>650ms` از کش providerها |
| `prune.after_refresh` / `after_run` / `after_test` | bool | `true` | اجرای خودکار حذف پس از رفرش منابع، اجرای فرمان یا تست سلامت |
| `prune.min_failures` | int | `1` | تعداد خطاهای تایم‌اوت تأییدشده برای حذف نود |
| `prune.max_remove_percent` | int | `0` | سقف ایمنی اختیاری در هر منبع (`0` = بدون سقف) |
| `prune.max_delay_ms` | int | `650` | حذف نودهای اندازه‌گیری‌شده‌ی کندتر از این مقدار؛ سقف سخت **650ms** |
| `discovery.enabled` | bool | `true` | فعال‌بودن کشف رایگان Shadowsocks / V2Ray |
| `discovery.max_ms` | int | `650` | بیشترین تأخیر TCP قابل‌قبول؛ سقف سخت **650ms** (کمتر مجاز) |
| `discovery.limit` | int | `12` | بیشترین سرور پذیرفته‌شده برای هر خانواده |
| `discovery.timeout` / `workers` | float/int | `2.0` / `16` | مهلت تست TCP (ثانیه) و تعداد تست‌های هم‌زمان |
| `discovery.shadowsocks_sources` | list | URL عمومی / لینک `ss://` | منابعی که برای Shadowsocks اسکن می‌شوند |
| `discovery.v2ray_sources` | list | URL عمومی / لینک V2Ray | منابعی که برای خانواده‌ی V2Ray (`vless`/`vmess`) اسکن می‌شوند |
| `discovered.shadowsocks` / `discovered.v2ray` | list | `[]` | بلوک مدیریت‌شده‌ی نوشته‌شده با `discover --apply`؛ هنگام بارگذاری با `static_proxies` ادغام می‌شود |

کشف، URLها یا لینک‌های تنظیم‌شده را دانلود و کاندیدها را پارس می‌کند، هر
اندپوینت را با TCP تست می‌کند، سرورهای قابل‌دسترس با تأخیر `<= max_ms` را نگه
می‌دارد و سریع‌ترین‌ها را تا سقف `limit` در هر خانواده نگه می‌کند. `--apply`
دیکشنری‌های کامل پروکسی mihomo را در بلوک مدیریت‌شده‌ی `discovered:` می‌نویسد
بدون این‌که کامنت‌های دیگر `settings.yaml` دست بخورند؛ `load_settings` آن‌ها را
در `static_proxies` ادغام می‌کند، متادیتای کشف (`latency_ms`، `source`،
`free` و ...) را حذف می‌کند و اندپوینت‌های تکراری را یکتا می‌کند. شکست دانلود
یک منبع ورودی‌های قبلی را حفظ می‌کند و اجرای جزئی (مثلاً فقط `--kind v2ray`)
بخش دیگر را دست‌نخورده نگه می‌دارد.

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
| `protocol` | خیر | str | فقط یک provider پروتکلی (`reality`، `vless`، `hysteria2`، …) |
| `providers` | خیر | list | فهرست صریح providerها (نام منبع و/یا `proto-*`)؛ پیش‌فرض همه‌ی منابع |
| `chain` | خیر | list | لایه‌های مخصوص همین تسک (`[tor]`)؛ `chain_layers` را override می‌کند |
| `managed` | خیر | bool | `false` = watchdog سریع‌ترین‌ها به این گروه دست نمی‌زند (گروه‌های لایه) |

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

### ۶.۵ب `protocols:` — provider هر پروتکل + کانفیگ مستقل

هر منبع دانلودشده به `ss`، `vmess`، `vless`، `v2ray`، `trojan`، `hysteria2`،
`tuic`، `anytls`، `socks5`، `socks`، `mixed`، `http`، `privoxy`، `burp`، `quic`
و `pac` تجزیه و در
`runtime/providers/proto-<name>.yaml` تجمیع می‌شود. نودهای VLESS دارای
`reality-opts` (public key) در `proto-reality.yaml` هم کپی می‌شوند.
`quic` از Hysteria2/TUIC و VLESS/VMess با `type=quic` ساخته می‌شود؛
`privoxy`/`burp` پروکسی‌های HTTP با برچسب خودشان‌اند؛ `pac` از فایل‌های
`FindProxyForURL` استخراج می‌شود. لیست‌های ساده‌ی `host:port` با
`default_protocol`، `label` و فیلتر `ports` هر منبع پردازش می‌شوند.

| فیلد | نوع | پیش‌فرض | معنی |
|---|---|---|---|
| `enabled` | list | همه‌ی پروتکل‌های پشتیبانی‌شده | پروتکل‌هایی که در `proto-*.yaml` جمع شوند |
| `max_per_provider` | int | `400` | سقف نود هر provider پروتکلی |
| `standalone` | list | reality/vless/hysteria2/vmess/trojan/ss/anytls/tuic/privoxy/burp/quic/pac/http/socks5/v2ray/socks/mixed | یک کانفیگ محلی برای هر پروتکل |

هر آیتم `standalone` به شکل `{name, protocol, port, socks_port, strategy}` است.
پورت‌های پیش‌فرض 1101–1117 (mixed) و 2101–2117 (SOCKS5) هستند. `reality` هیچ‌وقت
از منبع درخواست نمی‌شود؛ از نودهای VLESS ساخته می‌شود. `v2ray` خانواده‌ی
VLESS/VMess را پوشش می‌دهد و `socks`/`mixed` برچسب استخرهای SOCKS5 و mixed
هستند.

تسک می‌تواند مستقیم از یک پروتکل استفاده کند:

```yaml
  - name: task16-reality
    port: 1096
    socks_port: 2096
    strategy: url-test
    protocol: reality          # provider می‌شود proto-reality
```

`./proxbox-cli protocols` تعداد نود و سریع‌ترین نود اندازه‌گیری‌شده‌ی هر پروتکل
را نشان می‌دهد؛ `--test` اول تاریخچه‌ی سلامت را تازه می‌کند. همه‌ی پروتکل‌ها در
`fastest`، `configs`، `px`/`sx` و رَپِرها کامل دیده می‌شوند.

### ۶.۵ج پنل وب (`web:`) — جنگو، پورت 8009

`./proxbox-cli web` (یا `./web.sh`، و دستور جهانی `proxbox-web`) یک پنل وب
بدون دیتابیس اجرا می‌کند:

- همه‌ی پروتکل‌ها/providerها با تعداد نود، تعداد زنده و کمترین ms؛
- همه‌ی سرورهای زنده مرتب بر اساس ms (کمترین اول)؛ ردیف‌های با وضعیت `dead`
  به‌صورت پیش‌فرض پنهان‌اند (با تیک **Show dead servers**، `include_dead=1` یا
  `show_dead=true` نمایش داده می‌شوند؛ سرورهای ناشناخته/تست‌نشده می‌مانند)؛
- **ID** هر کانفیگ، نام پروتکل و دستور دقیق `./px ID`، `./sx ID` و
  `proxychains4 -f runtime/proxychains/<name>.conf`؛
- دکمه‌ی رفرش برای **همه‌ی پروتکل‌ها** یا **یک پروتکل**؛ فقط منابع مرتبط را
  دانلود می‌کند، `proto-*.yaml` را بازمی‌سازد، کانفیگ runtime را دوباره تولید
  و mihomo را reload می‌کند، provider انتخابی را health-check و رتبه‌بندی
  سریع‌ترین را تازه می‌کند. کار در پس‌زمینه اجرا می‌شود و مرورگر وضعیت را از
  `/api/refresh/status` می‌پرسد؛
- پنل‌های حذف خودکار و کشف رایگان با وضعیت زنده، دکمه‌های **Prune now / Dry
  run / Health check** و **Discover & apply / Probe only** که به `/api/prune`،
  `/api/discovery` و `/api/discovery/status` وصل‌اند.

| فیلد | پیش‌فرض | معنی |
|---|---|---|
| `web.host` | `0.0.0.0` | آدرس bind (`127.0.0.1` برای فقط خود سرور) |
| `web.port` | `8009` | پورت TCP؛ محدوده‌ی مجاز 1-65535 (عدد 80009 پورت معتبر نیست) |
| `web.secret` | مقدار توسعه | رزرو برای reverse proxy با TLS |

API: `GET /api/servers[?protocol=x&include_dead=1]`، `POST /api/refresh` با JSON
`{"protocol":"all"}`، `GET /api/refresh/status?job=ID`،
`GET|POST /api/prune`، `GET|POST /api/discovery`،
`GET /api/discovery/status`، `GET /healthz`. پاسخ `/api/servers` شامل
`total_servers`، `all_servers`، `hidden_dead`، `include_dead`، `prune` و
`discovery` است.

### ۶.۵د `layers:` و `chain_layers:` — لایه‌های رایگان انتقال

سه لایه‌ی محلی اختیاری: Tor، تونل DNS و inbound SOCKS محلی V2Ray/Xray. هر کدام
هم مستقل و هم زنجیره‌شده با همه‌ی کانفیگ‌ها قابل استفاده است.

| فیلد | نوع | پیش‌فرض | معنی |
|---|---|---|---|
| `layers.<name>.enabled` | bool/str | `auto` | `true`، `false` یا `auto` (auto = اگر پورت باز باشد) |
| `layers.<name>.kind` | str | `socks5` | `socks5`، `auto`، `protocol` |
| `layers.<name>.server` / `port` | str/int | 127.0.0.1:9050/7300/10808 | نقطه‌ی SOCKS محلی |
| `layers.<name>.listen_port` | int | 1151, 1153, 1154 | لیسنر mixed مستقل لایه |
| `layers.<name>.socks_port` | int | 2151, 2153, 2154 | لیسنر مستقل SOCKS5 |
| `layers.<name>.port_offset` | int | 100/300/400 | پورت کانفیگ ترکیبی = task.port + offset |
| `layers.<name>.chain` | list | `[]` | `all` یا نام تسک‌هایی که باید از آن رد شوند |
| `layers.<name>.start_command` / `stop_command` | str | `""` | فرآیند اختیاری برای `layers --start/--stop` |
| `chain_layers` | list | `[tor, dnstunnel, v2ray]` | لایه‌هایی که در صورت دسترس‌بودن به هر تسک اضافه می‌شوند |

رفتار:

- `enabled: auto` هنگام `load_settings` با پروب پورت حل می‌شود. لایه‌ی در دسترس
  نبودن **نادیده گرفته می‌شود**، نه خطا؛ پس تنظیمات پیش‌فرض روی ماشینی بدون
  سرویس Tor/تونل DNS/V2Ray هم کار می‌کند.
- کانفیگ‌های ترکیبی `<task>-via-<layer>` نام می‌گیرند و پورت مستقل دارند.
- mihomo اجازه‌ی `dialer-proxy` روی **گروه** را نمی‌دهد؛ بنابراین ProxBox یک
  provider همراه `<provider>__<layer>` می‌سازد که به همان فایل نودها اشاره می‌کند
  ولی `dialer-proxy: layer-<name>` دارد. گروه ترکیبی فقط از همان providerها
  استفاده می‌کند. این روش با `mihomo -t` و تست واقعی IP خروجی تأیید شده است.

```bash
./proxbox-cli layers                 # نقطه‌ی اتصال، باز/بسته، ms، تعداد کانفیگ ترکیبی
./proxbox-cli layers --start tor     # اجرای layers.tor.start_command
./proxbox-cli selftest               # تست منابع، پروتکل‌ها، لایه‌ها و IP خروجی
```

### ۶.۵ه اجرای آفلاین

```bash
./install.sh --offline                 # seeds/providers + venv موجود
./proxbox-cli setup --offline          # بازسازی همه‌ی فایل‌های runtime بدون شبکه
./proxbox-cli update --offline         # بارگذاری مجدد کش در mihomo
./proxbox-cli seed --export --limit 80 # کپی کش runtime در seeds/providers/
./proxbox-cli seed --restore           # بازگرداندن seeds به runtime/providers/
```

`refresh_sources(offline=True)` هیچ ارتباط شبکه‌ای ندارد: کش را نگه می‌دارد،
برای providerهای غایب `seeds/providers/*.yaml` را برمی‌گرداند و سپس
`rebuild_protocol_providers()` فایل‌های `proto-*` را محلی می‌سازد. برای اجرای
آفلاین به `bin/mihomo`، `./venv` و فایل‌های seed خودتان نیاز است (مخزن
داده‌ی نودهای دریافت‌شده را منتشر نمی‌کند).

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
**همه‌ی گروه‌های تسک مستقیم** اضافه می‌شوند (لیست `proxies:`) و می‌توانی دستی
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

این‌ها هم مثل آیتم‌های `shadowsocks` به همه‌ی گروه‌های تسک مستقیم اضافه
می‌شوند. گروه‌های پروتکل (`proto-*`)، لایه (`layer-*`) و ترکیبی (`*-via-*`)
لیست provider خودشان را نگه می‌دارند تا فیلتر/انتخاب پروتکل دور زده نشود.

---

## ۷) پورت‌ها، لیسنرها و استراتژی‌ها

### mixed در برابر socks

| لیسنر | پورت‌ها در این اسنپ‌شات | پروتکل‌ها | مناسب برای |
|---|---|---|---|
| `mixed` | 1081–1095 | SOCKS5 + HTTP CONNECT | proxychains4 (`px`)، `curl -x`، مرورگرها |
| `socks` | 2081–2095 | SOCKS5 (UDP فعال) | `sx`، `ALL_PROXY`، `curl --socks5-hostname` |

هر دو روی `general.listen` (پیش‌فرض `0.0.0.0`، پس `SERVER_IP:<port>` از
ماشین‌های دیگر هم کار می‌کند؛ proxychains محلی همچنان به `127.0.0.1` وصل
می‌شود) bind می‌شوند. لیسنرهای mihomo با `proxy: <group>` پیکربندی می‌شوند تا
به یک گروه قفل شوند.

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

کلاینت Go TLS در mihomo روی این هاست پشت CDN بالادستی به‌طور متناوب شکست می‌خورد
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

`fetcher.body_to_proxies()` کار را به `proxbox/protocols.py` می‌سپارد و این‌ها را
پشتیبانی می‌کند:

1. **YAML کلش**: اگر بدنه به دیکشنری با لیست `proxies` پارس شود، مستقیم
   پاک‌سازی می‌شود (هر پروتکلی که mihomo می‌فهمد).
2. **لیست لینک اشتراک** (base64 یا ساده): `ss://`، `vmess://`، `vless://`،
   `trojan://`، `hysteria2://`/`hy2://`، `tuic://`، `anytls://`، `socks5://`
   و `http://`، شامل پارامترهای XTLS-Reality (`pbk`، `sid`، `fp`).

هر منبع با `exclude_filter` و `protocols` خودش فیلتر، سپس بین پروتکل‌ها متعادل
و با `max_nodes` سقف‌گذاری و در نهایت dedupe می‌شود. همان پروکسی‌ها در
`runtime/providers/proto-<protocol>.yaml` تجمیع می‌شوند؛ نودهای VLESS دارای
کلید Reality در `proto-reality.yaml` هم نوشته می‌شوند. نام‌های تکراری داخل یک
provider با `-dupN` بازنام‌گذاری می‌شوند چون mihomo نام تکراری را دوست ندارد.

### رفتار رفرش

| فرمان | کاری که می‌کند |
|---|---|
| `./proxbox-cli setup` | رفرش همه‌ی منابع (در شکست کش قبلی می‌ماند) + تولید دوباره‌ی همه‌چیز |
| `./proxbox-cli setup` | رفرش همه‌ی منابع (در شکست کش قبلی می‌ماند) + تولید دوباره‌ی همه‌چیز |
| `./proxbox-cli setup --offline` | کش/seed را نگه می‌دارد و همه‌چیز را محلی می‌سازد، بدون شبکه |
| `./proxbox-cli update` | رفرش همه‌ی منابع + رفرش providerها + انتخاب خودکار گروه‌های select |
| `./proxbox-cli update --offline` | بارگذاری مجدد providerهای کش/seed بدون دانلود |
| `./proxbox-cli sources` | نمایش URL منبع، بازه، مسیر کش، تعداد نود کش‌شده |
| `./proxbox-cli protocols` | تعداد هر پروتکل + سریع‌ترین نود/ms |
| `./proxbox-cli list-sources` | واکشی اولین منبع در دسترس و چاپ پیش‌نمایش نودها |
| `./proxbox-cli seed --export --limit N` | کپی providerها در `seeds/` برای نصب آفلاین |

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

توابع `px1..pxN`، `sx1..sxN`، `px`، `sx`، `pxip`، `pxlist`، `pxconfigs`،
`pxprotocols`، `pxlayers`، `pxselftest`، `pxupdate` را تعریف می‌کند و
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
| `setup` | `[--offline]` | رفرش منابع + تولید دوباره‌ی فایل‌های runtime؛ `--offline` فقط از کش/seed |
| `start` | — | شروع mihomo، انتظار برای پورت‌ها، انتخاب خودکار گروه‌های select |
| `stop` | — | توقف mihomo |
| `restart` | — | توقف + شروع |
| `status` | — | حالت سرویس، باینری، پورت‌ها، نود فعلی + سرعت (ms) |
| `configs` (`conf`، `show`) | `[--refresh] [--json]` | همه‌ی مسیرهای کانفیگ + نود فعلی + سرعت (ms)؛ خروجی `configs.tsv/json` |
| `list` | `-v` | گروه‌ها، نود فعلی + ms، تعداد نود؛ `-v` همه‌ی نودها را لیست می‌کند |
| `switch` | `<group> <node>` | سوییچ دستی در گروه `select` |
| `pick` | `[task] [--regex R]` | سریع‌ترین نود زنده؛ اگر تاریخچه خالی باشد تست گروه را اجرا می‌کند |
| `fastest` (`top`) | `[-n N] [--regex R] [--refresh] [--task T] [--pick T] [--index K] [--best-all]` | رتبه‌بندی سرورها بر اساس ms (کمترین اول)، نمایش و انتخاب تعاملی برای یک کانفیگ؛ خروجی `runtime/fastest.txt/yaml` |
| `maintain` (`watchdog`) | `[--refresh] [--all] [--dry-run] [--quiet] [--json]` | اجرای فوری سیاست پرسرعت‌ترین: جایگزینی نود مرده در select و تست دوباره‌ی url-test/fallback |
| `update` | `[--quiet] [--offline]` | رفرش منابع، رفرش providerها، انتخاب دوباره‌ی سریع‌ترین نودهای زنده؛ `--offline` فقط کش |
| `protocols` | `[--test] [--json]` | تعداد نود هر پروتکل + سریع‌ترین نود/ms |
| `web` | `[--host H] [--port N]` | پنل وب Django: پروتکل‌ها/سرورهای زنده + ms (کمترین اول)، پنهان‌بودن سرورهای مرده به‌صورت پیش‌فرض، دکمه‌های رفرش/حذف/کشف، ID برای `./px`/`./sx`/proxychains4 |
| `prune` | `[--dry-run] [--healthcheck] [--no-reload] [--no-artifacts] [--timeout S] [--json]` | حذف نودهای قطعی مرده/تایم‌اوت/`>650ms` از کش providerها و بازسازی مصنوعات |
| `discover` (`discovery`) | `[--apply] [--dry-run] [--status] [--kind KIND] [--max-ms N] [--limit N] [--timeout S] [--workers N] [--json]` | تست منابع رایگان Shadowsocks/V2Ray (`<=650ms`) و ذخیره‌ی اختیاری در `discovered:` |
| `layers` | `[--json] [--test] [--start NAME] [--stop NAME]` | نقطه‌ی اتصال Tor/DNS/V2Ray، پورت باز، ms، کانفیگ‌های ترکیبی |
| `selftest` | `[--quick] [--json] [--limit N]` | منابع + پروتکل‌ها + لایه‌ها + IP خروجی/ms همه‌ی کانفیگ‌ها |
| `seed` | `[--export] [--restore] [--limit N]` | خروجی/بازگردانی `seeds/providers/*.yaml` برای نصب آفلاین |
| `upgrade` (`self-update`) | `[--check] [--force] [--stash] [--ref R] [--no-install] [--no-fetch] [--json]` | بروزرسانی خود ProxBox (git pull + نصب مجدد) با حفظ settings |
| `shims` | `[--remove]` | نصب/حذف دستورهای جهانی |
| `autoupdate` | `--install` / `--remove` | مدیریت هر دو کران‌جاب (رفرش منابع + watchdog سریع‌ترین؛ بدون فلگ = وضعیت) |
| `sources` | — | منابع، بازه‌ها، فایل‌های کش، تعداد نودها + سریع‌ترین نود/ms |
| `test` | `--skip-direct` | IP خروجی + ms رفت‌وبرگشت هر تسک + IP مستقیم (۲ تلاش برای هر URL) |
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
allow-lan: true
bind-address: '*'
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
  - {name: in-task1-eu,   type: mixed, listen: 0.0.0.0, port: 1081, proxy: task1-eu}
  - {name: socks-task1-eu, type: socks, listen: 0.0.0.0, port: 2081, proxy: task1-eu, udp: true}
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

### `runtime/configs.tsv` و `runtime/configs.json`

اسنپ‌شات زنده که توسط `configs`، `status`، `list`، `maintain`، `update` و
`start` نوشته می‌شود (best effort؛ mihomo ممکن است خاموش باشد):

```
# index / name / mixed / socks / strategy / delay_ms / status / node / config
1	task1-eu	1081	2081	url-test	305	alive	🇩🇪 Nuremberg, BY, Germany	/abs/runtime/proxychains/task1-eu.conf
...
```

`px -l` و `sx -l` همین فایل را می‌خوانند، پس جدول میان‌برها نود فعلی و سرعت ms
را بدون تماس با کنترلر نشان می‌دهد.

### `runtime/tasks.tsv`

```
name	port	socks_port
task1-eu	1081	2081
...
```

توسط `px`/`sx` به‌عنوان جدول پشتیبان استفاده می‌شود.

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
`MIHOMO_LOG`، `ALIASES_DIR`، `TASKS_FILE`، `ALIASES_SH`، `CONFIGS_TSV`،
`CONFIGS_JSON`، `FASTEST_TXT`، `FASTEST_YAML`، `SERVICE_NAME`،
`SERVICE_FILE`، `ensure_dirs()`.

اول یک فایل تولیدی جدید را این‌جا اضافه کن، بعد در `configgen.py` استفاده کن.

### `discovery.py` / `prune.py` / `fastest.py`

- `discovery.status(settings)`، `run_discovery(settings, ...)`،
  `discover_section(...)`، `apply_discovery(result, settings_path=None)` —
  کشف رایگان Shadowsocks/V2Ray، تست TCP، سقف 650ms و به‌روزرسانی امن بلوک
  مدیریت‌شده‌ی `discovered:` با حفظ کامنت‌ها.
- `prune.run_prune(settings, controller, ...)`، `summary_text(stats)` — حذف
  نودهای قطعی مرده/تایم‌اوت/`>650ms`، بازسازی providerهای پروتکل، کانفیگ‌های
  runtime و مصنوعات سریع‌ترین، و reload خودکار mihomo.
- `fastest` — سقف سخت 650ms، رتبه‌بندی سریع‌ترین نودها و سیاست تعمیر مشترک بین
  `fastest`، `maintain`، `prune` و تولید کانفیگ.

### `settings.py`

- `DEFAULTS` — پیش‌فرض‌های کامل.
- `load_settings(path=None)` — خواندن YAML، ادغام سطحی، اعتبارسنجی.
- `subscription_sources(s)` — لیست نرمال‌شده‌ی دیکشنری منابع؛ `subscription:`
  قدیمی به یک لیست تک‌عضوی با نام `shadowmere` تبدیل می‌شود.
- `SettingsError` — خطاهای اعتبارسنجی رو به کاربر.

### `configgen.py`

- `build_static_proxies(s)` — ادغام `static_proxies` + `shadowsocks` +
  ورودی‌های ادغام‌شده‌ی `discovered.shadowsocks`/`discovered.v2ray` (متادیتا حذف
  و اندپوینت‌های تکراری یکتا می‌شوند).
- `build_mihomo_config(s)` — تولید دیکشنری mihomo.
- `_write_aliases(s)` — `runtime/aliases.sh` + `bin/aliases/pxN,sxN`.
- `_write_tasks_tsv(s)` — جدول تسک‌ها.
- `generate_configs(settings_path=None)` — نوشتن کانفیگ، فایل‌های proxychains،
  جدول تسک‌ها، aliasها؛ ساخت فایل پرووایدر خالی وقتی نیست. قالب proxychains
  مقادیر `TASK_NAME` / `TASK_INDEX` را می‌گیرد و یک اسنپ‌شات زنده‌ی
  `configs.tsv`/`configs.json` هم (به‌صورت best effort) نوشته می‌شود.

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

### `views.py`

نمای مشترک «نود فعلی + سرعت (ms)» که همه‌ی رابط‌ها از آن استفاده می‌کنند.

- `latest_delay(proxy)` — جدیدترین تأخیر مثبت (ms) از history.
- `snapshot(settings, controller=None)` — یک ردیف برای هر تسک: پورت‌ها،
  استراتژی، مسیر کانفیگ، نود انتخاب‌شده، `delay`، `status`، `node_count`.
- `provider_fastest(settings, source, controller=None)` — سریع‌ترین نود
  اندازه‌گیری‌شده‌ی یک provider (برای `sources`).
- `write_configs(rows)` / `write_snapshot(settings, controller=None)` — ذخیره‌ی
  `runtime/configs.tsv` + `runtime/configs.json`؛ وقتی mihomo خاموش است
  به‌جای خطا `ms n/a` می‌دهد.

### `updater.py`

موتور بروزرسانی خودکار پشت `./update.sh` و `proxbox-cli upgrade`.

- `check(fetch=True)` — گزارش JSON-friendly (نسخه، کامیت، behind/ahead،
  dirty، `update_available`).
- `pull(ref=None, stash=False)` — فقط fast-forward؛ بدون `--stash` به working
  tree تغییریافته دست نمی‌زند، سپس stash را برمی‌گرداند و تعارض را گزارش می‌کند.
- `reinstall()` — اجرای `install.sh --refresh` با `PROXBOX_UPGRADE=1`.
- `current_version()` — خواندن `__version__` از دیسک بعد از pull.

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
./proxbox-cli layers
./proxbox-cli prune --dry-run
./proxbox-cli discover --status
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
| provider صفر نود دارد | `./proxbox-cli update`؛ اگر دانلود شکست بخورد کش قبلی می‌ماند؛ شبکه/میزبان بالادستی را چک کن |
| `doctor`: subscription unreachable | `subscription.url`/`user_agent` را چک کن؛ `list-sources` را امتحان کن |
| رفرش provider شکست می‌خورد (`503`، timeout) | `update` به ریلود کامل کانفیگ برمی‌گردد؛ `journalctl` را چک کن |
| `sx`: unknown task | `./px -l` / `./sx -l`؛ بعد از ویرایش تسک‌ها `setup` بزن |
| `sx` به‌جای socks از mixed استفاده می‌کند | پورت socks هنوز گوش نمی‌دهد؛ restart کن یا منتظر start بمان |
| سرویس systemd بالا نمی‌آید | `journalctl -u proxbox -e`؛ جابه‌جایی پوشه نیاز به نصب دوباره دارد |
| autoupdate اجرا نمی‌شود | `./proxbox-cli autoupdate`؛ `logs/autoupdate.log`؛ cron فعال است؟ |
| ابزار استاتیک Go پروکسی را نادیده می‌گیرد | از `sx` یا گزینه‌ی `--proxy` خود ابزار استفاده کن |
| برنامه‌ی UDP-محور کار نمی‌کند | proxychains UDP ندارد؛ از SOCKS5 بومی با `sx` استفاده کن |
| سرورهای مرده در پنل دیده نمی‌شوند | رفتار پیش‌فرض است؛ تیک **Show dead servers** را بزن یا `/api/servers?include_dead=1` را صدا بزن |
| یک منبع کشف خطا می‌دهد | ورودی‌های قبلی حفظ می‌شوند؛ با `./proxbox-cli discover --status` یا `--json` خطای منابع را ببین |
| سرعت هیچ‌وقت از 650ms بیشتر نمی‌شود | سیاست سخت پروژه است؛ `fastest.max_delay_ms`، `prune.max_delay_ms` و `discovery.max_ms` به 650ms محدود می‌شوند |

### لاگ‌ها

- systemd: `journalctl -u proxbox -e` / `journalctl -u proxbox -f`
- حالت پس‌زمینه: `logs/mihomo.log`
- آپدیت خودکار: `logs/autoupdate.log`

---

## ۱۷) امنیت و محدودیت‌ها

- نودهای اشتراک **عمومی** هستند: اپراتور نود می‌تواند ترافیک را ببیند/لاگ کند.
  هرگز رمز، بانک یا لاگین حساس را از آن‌ها رد نکن. برای کار حساس از
  `shadowsocks:`/`static_proxies:` با سرور خودت استفاده کن.
- لیسنرهای پروکسی به‌طور پیش‌فرض روی `0.0.0.0` bind می‌شوند، پس همه‌ی
  پورت‌ها روی IP سرور و هم `127.0.0.1` فعال‌اند. احراز هویت ندارند: با
  فایروال محدودشان کنید (یا برای فقط لوکال `general.listen: "127.0.0.1"`).
- `controller_secret` را عوض کنید.
- REST API (`external-controller`) فقط loopback و احراز هویت‌شده است.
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
- ارتقای کد: `./update.sh` (یا `./install.sh --update`) را بزن. چک‌اوت گیت را
  fast-forward می‌کند و بعد دپندنس‌های venv، `runtime/`، کران، systemd و
  دستورهای جهانی را بازسازی می‌کند. `settings.yaml` هیچ‌وقت بازنویسی نمی‌شود.
- بررسی قبل از بروزرسانی: `./update.sh --check` / `./proxbox-cli upgrade --check`
  (exit 2 = بروزرسانی موجود است). خروجی ماشین‌خوان: `--json`.
- working tree تغییر‌یافته: اول commit کن، یا `./update.sh --stash` بزن
  (stash → pull → restore؛ تعارض restore گزارش می‌شود و بی‌صدا دور نمی‌ریزد).
- بازسازی بدون git: `./install.sh --refresh`.
- بازگشت: پوشه‌ی قبلی را برگردان (یا `git reset --hard <commit>`) و
  `./install.sh --refresh` بزن.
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

# کانفیگ‌ها + سرعت (ms)
./proxbox-cli configs
./proxbox-cli configs --refresh --json
px -l | sx -l

# بروزرسانی خود ProxBox
./update.sh --check
./update.sh
./install.sh --refresh

# انتخاب نود زنده
./proxbox-cli pick
./proxbox-cli pick task15-us-manual

# استفاده (از هر پوشه‌ای)
proxychains4 -f runtime/proxychains/task1-eu.conf curl -s https://api.ipify.org
proxychains4 --task task1-eu curl -s https://api.ipify.org
~/proxybox/proxychains4 -f runtime/proxychains/task1-eu.conf curl -s ...
px 1 curl -s https://api.ipify.org
sx 1 curl -s https://api.ipify.org
px 13 curl -s https://api.ipify.org     # IPهای چرخشی
source ./aliases.sh && px5 curl -s https://api.ipify.org

# SOCKS / HTTP مستقیم
curl --socks5-hostname 127.0.0.1:2085 https://api.ipify.org
curl -x http://127.0.0.1:1085 https://api.ipify.org

# کشف رایگان + حذف خودکار + فیلتر مرده‌ها
./proxbox-cli discover --status
./proxbox-cli discover --apply          # تست SS/V2Ray رایگان <=650ms و ذخیره
./proxbox-cli discover --kind v2ray --apply
./proxbox-cli prune --dry-run
./proxbox-cli prune
./proxbox-cli web                       # ردیف‌های مرده پنهان؛ تیک Show dead servers

# توسعه
#   settings.yaml را ویرایش کن -> tasks / subscriptions / shadowsocks / static_proxies / discovery
#   ./proxbox-cli setup && ./proxbox-cli restart
```

---

*پایان `docs/PROJECT.fa.md`. نسخه‌ی انگلیسی: `docs/PROJECT.en.md`.*
