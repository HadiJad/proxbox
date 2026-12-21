# ProxBox — کلاینت پروکسی ایزوله برای سرور اوبونتوی command-base

مجموعه‌ای خودکفا و ایزوله از **mihomo** (هسته Clash.Meta، متن‌باز و رایگان) با
**اشتراک سایتمر** که هر ساعت خودکار به‌روزرسانی می‌شود، به‌همراه کانفیگ‌های آماده‌ی
**proxychains4** برای هر وظیفه (task).

> نسخه: 1.1.0 — باینری همراه: mihomo v1.19.34 (linux amd64؛ برای arm64 در زمان نصب دانلود می‌شود)
>
> **جدید در 1.1:** دستورهای جهانی `proxychains4` / `px` / `sx` / `proxbox`
> (اجرا از هر پوشه‌ای، از جمله `~/proxybox/proxychains4`)، نمایش سرعت به
> **ms** در همه‌ی نماهای کانفیگ، بروزرسان خودکار (`./update.sh`)، کشف رایگان
> Shadowsocks / V2Ray، حذف خودکار نودهای مرده/`>650ms` و پنل وبی که سرورهای
> مرده را به‌صورت پیش‌فرض پنهان می‌کند.

---

## ۱) معماری در یک نگاه

```
                 ┌── proxychains4 -f runtime/proxychains/task1-eu.conf      ──► پورت 1081 ──► گروه task1-eu (سریع‌ترین نود EU)
هر کار/برنامه ───┼── proxychains4 -f runtime/proxychains/task2-fastest.conf ──► پورت 1082 ──► گروه task2-fastest (سریع‌ترین نود کل لیست)
                 └── proxychains4 -f runtime/proxychains/task3-manual.conf  ──► پورت 1083 ──► گروه task3-manual (انتخاب دستی)

                                                              mihomo (باینری داخل پروژه)
                                                                        │
                                                                        ▼
                                          اشتراک سایتمر (b64sub) — هر ۳۰ دقیقه خودکار آپدیت + health-check هر ۵ دقیقه
```

- mihomo به‌طور پیش‌فرض روی `0.0.0.0` گوش می‌دهد: همه‌ی پورت‌های پروکسی هم روی
  IP سرور (`SERVER_IP:<port>`) و هم روی `127.0.0.1` فعال‌اند. برای فقط لوکال،
  در `settings.yaml` مقدار `general.listen: "127.0.0.1"` را بگذارید.
- هر پورت با فیلد `proxy:` مستقیماً به یک گروه گره خورده و از rules عبور نمی‌کند.
- گروه‌های `url-test` همیشه **سریع‌ترین نود سالم (کمترین ms)** را انتخاب می‌کنند (`tolerance: 0`)؛ نود که بمرد، خودکار جایش را نود بعدی می‌گیرد. یک watchdog دو دقیقه‌ای بین آپدیت‌های اشتراک، سرورهای مرده/کند را جایگزین می‌کند. یعنی دیگر هیچ‌وقت نیازی به ویرایش دستی JSON/YAML نداری.
- با `./proxbox-cli fastest` همه‌ی سرورها بر اساس ms رتبه‌بندی می‌شوند و می‌توانی یکی را به‌صورت تعاملی به یک کانفیگ وصل کنی.

## ۲) وعده‌ی ایزوله‌بودن (چیزی به سرور شما لطمه نمی‌زند)

| موضوع | توضیح |
|---|---|
| محیط پایتون | همه‌ی ابزارهای پایتون فقط داخل `venv/` خود پروژه اجرا می‌شوند؛ هیچ پکیجی به پایتون سیستم اضافه نمی‌شود (بدون `pip install` سراسری و بدون `--break-system-packages`) |
| باینری mihomo | داخل `bin/` خود پروژه است؛ چیزی در `/usr/bin` یا `/usr/local/bin` کپی نمی‌شود |
| کانفیگ‌های proxychains4 | داخل `runtime/proxychains/` با فلگ `-f` استفاده می‌شوند؛ فایل `/etc/proxychains4.conf` سیستم **دست نمی‌خورد**. رَپِر پروژه فقط مسیر نسبی `-f` را حل می‌کند و بعد باینری واقعی `/usr/bin/proxychains4` را `exec` می‌کند |
| دستورهای جهانی (به‌درخواست شما) | `install.sh` دستورهای `proxychains4`، `px`، `sx`، `proxbox`، `proxbox-update`، `proxbox-web` و `opx` را در `/usr/local/bin` (با sudo) یا `~/.local/bin` لینک می‌کند و سیم‌لینک‌های سازگاری `~/proxbox` و `~/proxybox` را می‌سازد. `--no-global` این کار را رد می‌کند و `./uninstall.sh` حذفش می‌کند |
| تغییرات سیستم‌سطح (فقط این‌ها) | ۱) پکیج apt سیستمی `proxychains4` اگر نبود نصب می‌شود ۲) اگر `install.sh` را با root/sudo اجرا کنید، فایل واحد `/etc/systemd/system/proxbox.service` ساخته می‌شود (با `uninstall.sh` حذف می‌شود) |
| فایروال | پورت‌های پروکسی روی `0.0.0.0` (IP سرور + loopback) فعال‌اند؛ در فایروال باز/محدود کنید یا `general.listen: "127.0.0.1"` بگذارید |

## ۳) پیش‌نیازها

- Ubuntu Server 20.04+ یا هر Debian‌مشابه (فقط command-line)
- `python3` (حداقل 3.8) + پکیج `python3-venv` (در صورت نبود، install.sh خودش با sudo نصب می‌کند)
- دسترسی اینترنت

## ۴) نصب صفر تا صد

```bash
tar xzf proxbox-1.1.0.tar.gz
cd proxbox
./install.sh
```

تمام! `install.sh` به‌ترتیب این کارها را انجام می‌دهد: اعتبارسنجی sha256 باینری همراه → ساخت venv ایزوله → نصب دپندنس‌ها → نصب `proxychains4` در صورت نبود → تولید کانفیگ‌ها → نصب **دستورهای جهانی** (`proxychains4`، `px`، `sx`، `proxbox` و ...) → نصب سرویس systemd (فقط اگر root باشید) → اجرا → تست خروجی → doctor.

**فلگ‌های اختیاری:**

| فلگ | کار |
|---|---|
| `--no-systemd` | سرویس systemd نصب نشود (اجرای دستی با `./start.sh`) |
| `--no-start` | فقط نصب؛ سرویس را خودت بعداً استارت کن |
| `--no-autoupdate` | کران‌جاب آپدیت خودکار منابع نصب نشود |
| `--no-global` | دستورهای جهانی/سیم‌لینک‌ها نصب نشوند |
| `--shims-only` | فقط دستورهای جهانی را (دوباره) نصب کن |
| `--refresh` | همین نسخه را بازسازی کن (بدون git pull) |
| `--update` | بروزرسانی: `git pull` + بازسازی + ری‌استارت |
| `--offline` | بدون اینترنت: `seeds/providers/` و venv موجود استفاده می‌شود |
| `--check-update` | فقط بررسی کن آیا کامیت جدیدی هست (exit 2 = بله) |
| `--force-download` | باینری mihomo را دوباره دانلود کن |

اگر بدون sudo اجرا کنید: systemd نصب نمی‌شود و `install.sh` فقط می‌گوید چطور با `./start.sh` اجرا کنید. اگر با `sudo ./install.sh` اجرا کنید، سرویس با ریبوت هم خودکار بالا می‌آید.

**نصب آفلاین (بدون هیچ اینترنتی):**

```bash
./install.sh --offline          # seeds/providers/*.yaml را برمی‌گرداند و از ./venv استفاده می‌کند
./proxbox-cli setup --offline   # همه‌ی کانفیگ‌ها فقط از کش محلی ساخته می‌شوند
./proxbox-cli update --offline  # کش را دوباره به mihomo می‌دهد، بدون دانلود
```

پروژه داده‌ی نودهای دریافت‌شده را منتشر نمی‌کند. `seeds/providers/` یک کش
محلی است که بعد از هر اجرای آنلاین با `./proxbox-cli seed --export --limit 80`
می‌سازید (شامل اطلاعات واقعی نودهاست، پس در git نادیده گرفته می‌شود) و
`seed --restore` دوباره آن را به `runtime/providers/` برمی‌گرداند. برای اجرای
کاملاً آفلاین به `bin/mihomo`، `./venv` آماده و فایل‌های seed خودتان نیاز دارید.

## ۵) شروع سریع — فرمان‌های اول

```bash
./proxbox-cli status        # پورت‌ها + نود فعلی + سرعت (ms)، سریع‌ترین اول
./proxbox-cli configs       # همه‌ی فایل‌های کانفیگ + نود + سرعت (ms)
./proxbox-cli protocols     # ss/vmess/vless/trojan/hysteria2/anytls/privoxy/burp/quic/pac/... + ms
./proxbox-cli web           # پنل وب Django: همه پروتکل‌ها + ms روی http://SERVER_IP:8009/
./proxbox-cli layers        # وضعیت Tor / DNS tunnel / V2Ray (اختیاری)
./proxbox-cli selftest      # تست یک‌باره‌ی منابع/پروتکل‌ها/لایه‌ها/کانفیگ‌ها
./proxbox-cli list          # گروه‌ها + نود فعلی + سرعت (ms)
./proxbox-cli test          # IP خروجی + زمان رفت‌وبرگشت (ms) هر پورت
./proxbox-cli doctor        # چک کامل سلامت محیط و زنجیره
proxychains4 -f runtime/proxychains/task1-eu.conf curl -s https://api.ipify.org
```

**استفاده از هر جای سرور (بدون `cd`):**

```bash
proxychains4 -f runtime/proxychains/task1-eu.conf curl -s https://api.ipify.org
proxychains4 -f task1-eu.conf curl -s https://api.ipify.org
proxychains4 --task task1-eu curl -s https://api.ipify.org
~/proxybox/proxychains4 -f runtime/proxychains/task1-eu.conf curl -s ...
proxychains4 --help-tasks          # جدول taskها
px 1 curl -s https://api.ipify.org # میان‌برهای جهانی هم نصب می‌شوند
proxbox configs                    # CLI مدیریت، جهانی
```

رَپِر ابتدا باینری واقعی `/usr/bin/proxychains4` را پیدا می‌کند، مسیر نسبی
`runtime/proxychains/...` را نسبت به ریشه‌ی پروژه حل می‌کند، سپس باینری واقعی
را `exec` می‌کند. `proxychains4 --task <name>` فقط یک راحتی پروژه‌ای است.

**میان‌برهای آماده (بدون حفظ‌کردن مسیر):**

```bash
px -l                       # لیست همه کانفیگ‌ها (taskها + پروتکل‌ها) + نود فعلی + ms
px 1 curl -s https://api.ipify.org     # proxychains4 روی task اول
sx 2 curl -s https://api.ipify.org     # مسیر SOCKS5 روی task دوم
source ./aliases.sh         # بارگذاری px1..pxN / sx1..sxN در همین شل
px5 curl -s https://api.ipify.org
```

## ۶) هر فایل این پروژه چه‌کار می‌کند؟

```
proxbox/
├── install.sh                 ← نصب/بازسازی کامل خودکار (بخش ۴ را ببینید)
├── update.sh                  ← بروزرسان خودکار: git pull + install.sh --refresh
├── uninstall.sh               ← حذف کامل شامل دستورهای جهانی (فلگ --yes برای بدون سوال)
├── proxychains4               ← رَپِر جهانی: مسیر نسبی -f را حل می‌کند، بعد باینری واقعی
├── proxbox-cli                ← ورپر bash؛ CLI مدیریت را داخل venv ایزوله اجرا می‌کند
├── px / sx                    ← اجرای هر فرمان از مسیر proxychains4 / SOCKS5
├── aliases.sh                 ← source کن تا px1..pxN و sx1..sxN داشته باشی
├── start.sh / stop.sh / status.sh ← میان‌برهای همان CLI (./start.sh == ./proxbox-cli start)
├── settings.yaml              ← ⭐ تنها فایلی که معمولاً ویرایش می‌کنید (مرجع کامل: بخش ۸)
├── requirements.txt           ← دپندنس‌های پایتون که فقط در venv نصب می‌شوند
├── LICENSE                    ← مجوز MIT
├── README.fa.md / README.en.md ← همین مستندات (فارسی/انگلیسی)
├── docs/
│   ├── PROJECT.fa.md          ← مرجع کامل پروژه (معماری، تنظیمات، توسعه، عیب‌یابی)
│   ├── PROJECT.en.md          ← same complete reference (English)
│   ├── TUTORIAL.fa.md         ← آموزش صفر تا صد قدم‌به‌قدم (فارسی)
│   └── TUTORIAL.en.md         ← same tutorial (English)
├── proxbox/                   ← پکیج پایتون مدیریت (داخل venv اجرا می‌شود)
│   ├── __init__.py            ← نسخه پروژه و ثابت‌ها (نام provider و سرویس)
│   ├── paths.py               ← همه‌ی مسیرهای پروژه این‌جا مرکزی شده‌اند؛ اگر ساختار پوشه‌ها را عوض کنید فقط همین فایل را تغییر دهید
│   ├── settings.py            ← خواندن و اعتبارسنجی settings.yaml (ادغام با پیش‌فرض‌ها، چک پورت/استراتژی تکراری)
│   ├── configgen.py           ← قلب تولید کانفیگ: settings.yaml را به runtime/config.yaml (قالب mihomo) و کانفیگ‌های proxychains تبدیل می‌کند
│   ├── fetcher.py             ← دانلود subscription سایتمر (با UA مرورگر)، decode base64 و پارس ss:// ها
│   ├── controller.py          ← کلاینت REST برای external-controller mihomo (list/switch/update)
│   ├── views.py               ← نمای مشترک کانفیگ‌ها: نود فعلی + سرعت (ms) برای هر task
│   ├── updater.py             ← موتور بروزرسانی خودکار برای ./update.sh و `proxbox-cli upgrade`
│   ├── tester.py              ← تست IP خروجی از مسیر SOCKS هر پورت + IP مستقیم + ms
│   └── cli.py                 ← تعریف فرمان‌های CLI و منطق start/stop و doctor
├── bin/
│   ├── mihomo                 ← باینری mihomo v1.19.34 (amd64، همراه بسته)
│   ├── mihomo.sha256          ← هش باینری برای اعتبارسنجی در install.sh
│   └── aliases/               ← اجرایی‌های تولیدشده px1..pxN و sx1..sxN
├── templates/
│   ├── proxychains.conf.tmpl  ← قالب کانفیگ proxychains (متغیرهای ${LISTEN} و ${PORT})
│   └── proxbox.service.tmpl   ← قالب unit سیستم‌دی (${SERVICE_USER}، ${PROJECT_DIR}، ...)
├── runtime/                   ← ⚙️ تولیدشده — دستی ویرایش نکنید
│   ├── config.yaml            ← کانفیگ نهایی mihomo (خروجی configgen)
│   ├── providers/*.yaml       ← کش محلی هر منبع اشتراک (ss:// → proxies)
│   ├── proxychains/*.conf     ← یک کانفیگ آماده برای هر task
│   ├── configs.tsv / .json    ← نود فعلی + سرعت (ms) هر task (ورودی px -l و sx -l)
│   ├── fastest.txt / .yaml    ← سریع‌ترین سرورها، کمترین ms اول
│   ├── tasks.tsv / aliases.sh ← جدول پورت‌ها و توابع شل
│   └── mihomo.pid / cache.db  ← فایل‌های اجرایی mihomo
└── logs/
    ├── mihomo.log             ← لاگ mihomo (با ./proxbox-cli status مسیرش چاپ می‌شود)
    └── autoupdate.log         ← لاگ کران‌جاب آپدیت خودکار منابع
```

## ۷) مرجع فرمان‌های CLI

| فرمان | کار |
|---|---|
| `./proxbox-cli setup` | بازتولید همه‌ی فایل‌های runtime از settings.yaml (بعد از هر تغییر settings اجرا کنید) |
| `./proxbox-cli setup --offline` | همان، ولی فقط از کش/seed محلی و بدون اینترنت |
| `./proxbox-cli start` | اجرای mihomo (اگر unit systemd نصب باشد از آن استفاده می‌کند، وگرنه background + pid) |
| `./proxbox-cli stop` | توقف |
| `./proxbox-cli restart` | ری‌استارت |
| `./proxbox-cli status` | وضعیت سرویس/پورت‌ها + نود فعلی + سرعت (ms) — مرتب‌شده بر اساس ms |
| `./proxbox-cli configs` | **همه‌ی فایل‌های کانفیگ + نود فعلی + سرعت (ms)** — مرتب‌شده بر اساس ms، شناسه = پورت mixed؛ خروجی `runtime/configs.tsv/.json` |
| `./proxbox-cli configs --refresh --json` | تست مجدد ms / خروجی ماشین‌خوان |
| `./proxbox-cli list` | گروه‌ها + نود فعلی + سرعت (ms) |
| `./proxbox-cli list -v` | نام تک‌تک نودهای هر گروه (نود فعلی با ms) |
| `./proxbox-cli switch task3-manual "NODE-NAME"` | انتخاب دستی نود در گروه select |
| `./proxbox-cli update` | دانلود فوری همه‌ی منابع + رفرش پروکسی‌های mihomo |
| `./proxbox-cli update --offline` | فقط کش/seed را دوباره بارگذاری کن (بدون دانلود) |
| `./proxbox-cli protocols` | تعداد نود هر پروتکل + سریع‌ترین ms اندازه‌گیری‌شده |
| `./proxbox-cli protocols --test` | تست مجدد سلامت، سپس رتبه‌بندی هر پروتکل |
| `./proxbox-cli web` | پنل وب Django روی پورت 8009: همه پروتکل‌ها/سرورهای زنده + ms (کمترین اول)، پنهان‌بودن سرورهای مرده به‌صورت پیش‌فرض، دکمه‌های رفرش/حذف/کشف |
| `./web.sh` | همان پنل وب (میان‌بر؛ پس از نصب: `proxbox-web`) |
| `./proxbox-cli layers` | Tor / DNS tunnel / V2Ray: پورت، باز/بسته، ms |
| `./proxbox-cli layers --start tor` | اجرای `layers.tor.start_command` |
| `./proxbox-cli prune` | حذف نودهای قطعی مرده/تایم‌اوت/`>650ms` از کش providerها (`--dry-run`، `--json`) |
| `./proxbox-cli discover --status` | منابع کشف رایگان Shadowsocks / V2Ray و تعداد ذخیره‌شده‌ها |
| `./proxbox-cli discover --apply` | دریافت/تست منابع رایگان Shadowsocks / V2Ray (`<=650ms`)، ذخیره‌ی سریع‌ترین‌ها و بازسازی کانفیگ‌ها |
| `./proxbox-cli discover --kind shadowsocks` | محدودکردن کشف به `shadowsocks` یا `v2ray` (نام‌های جایگزین: `ss`، `vless`، `vmess`، `all`) |
| `./proxbox-cli selftest` | منابع + پروتکل‌ها + لایه‌ها + IP خروجی/ms همه‌ی کانفیگ‌ها |
| `./proxbox-cli seed --export --limit 80` | کپی کش فعلی در `seeds/providers/` |
| `./proxbox-cli seed --restore` | برگرداندن `seeds/providers/` به `runtime/providers/` |
| `./proxbox-cli upgrade` | **بروزرسانی خود ProxBox** (git pull + نصب مجدد) با حفظ settings |
| `./proxbox-cli upgrade --check` | فقط بررسی؛ exit 2 = بروزرسانی موجود است |
| `./proxbox-cli shims` | نصب مجدد دستورهای جهانی؛ `--remove` برای حذف |
| `./proxbox-cli autoupdate --install` | نصب هر دو کران‌جاب: رفرش منابع (هر ۳۰ دقیقه) + watchdog سریع‌ترین (هر ۲ دقیقه) |
| `./proxbox-cli autoupdate --remove` | حذف هر دو کران‌جاب خودکار |
| `./proxbox-cli sources` | لیست منابع + بازه‌ی آپدیت + تعداد نود کش‌شده |
| `./proxbox-cli test` | IP خروجی + زمان رفت‌وبرگشت (ms) هر پورت در برابر IP مستقیم |
| `./proxbox-cli sources` | منابع + سریع‌ترین نود هر منبع + ms |
| `./proxbox-cli run task1-eu -- curl https://...` | اجرای هر فرمان از مسیر proxychains4 همان task |
| `./proxbox-cli pick [task]` | انتخاب خودکار سریع‌ترین نود **زنده** برای گروه‌های select |
| `./proxbox-cli fastest` | **رتبه‌بندی سرورها بر اساس ms (کمترین اول)** + انتخاب تعاملی و اتصال به یک کانفیگ |
| `./proxbox-cli fastest --pick task2-fastest --index 1` | غیرتعاملی: سریع‌ترین سرور را به یک task وصل کن |
| `./proxbox-cli fastest --best-all` | سریع‌ترین سرور زنده را برای همه‌ی گروه‌های select انتخاب کن |
| `./proxbox-cli maintain` | اجرای فوری سیاست پرسرعت‌ترین: جایگزینی سرورهای مرده/کند |
| `./proxbox-cli list-sources` | پیش‌نمایش محتوای فعلی subscription (تعداد و کشور نودها) |
| `./proxbox-cli doctor` | چک سلامت کامل (python، باینری، پورت‌ها، API، اشتراک، proxychains، مسیر پروکسی) |
| `./proxbox-cli where` | چاپ مسیرهای مهم پروژه |

## ۸) مرجع settings.yaml (تک‌تک فیلدها)

### بخش `subscription`
| فیلد | معنی |
|---|---|
| `url` | آدرس اشتراک. پیش‌فرض سایتمر: `https://shadowmere.xyz/api/b64sub`. هر subscription سازگار با clash/base64 دیگری (v2ray، کلیش و ...) را می‌توانید بگذارید |
| `mirror_url` | آینه پشتیبان؛ در `doctor` و `list-sources` اگر آدرس اصلی نشد امتحان می‌شود |
| `user_agent` | User-Agent شبیه مرورگر برای دریافت منابع رایگان (بعضی منابع بدون آن 403 می‌دهند) |
| `interval_seconds` | فاصله‌ی رفرش خودکار اشتراک (پیش‌فرض 1800 = هر ۳۰ دقیقه) |
| `exclude_filter` | regex اسم نودهایی که حذف شوند؛ پیش‌فرض نودهای ایران. خالی بگذارید تا همه بمانند |
| `protocols` | نوع لینک‌هایی که از این منبع نگه داشته شود (پیش‌فرض همه: ss/vmess/vless/trojan/hysteria2/tuic/anytls/socks5/http/privoxy/burp/quic/pac) |
| `default_protocol` | پروتکل خطوط ساده‌ی `host:port` (پیش‌فرض `http`؛ برای لیست Privoxy مثلاً `privoxy`) |
| `label` | برچسب اجباری پروتکل برای همه‌ی نودهای این منبع (مثلاً `burp`) |
| `ports` | فقط پورت‌های مجاز همین منبع (مثلاً `[8118]` برای Privoxy) |
| `max_nodes` | سقف تعداد نود بعد از توزیع بین پروتکل‌ها (۰ = بی‌نهایت؛ پیش‌فرض ۲۰۰) |

### بخش `subscriptions` — چند منبع رایگان هم‌زمان
هر آیتم یک provider مستقل در `runtime/providers/<name>.yaml` می‌سازد و در
پروتکل‌های تجمیعی هم شرکت می‌کند. فایل پیش‌فرض settings.yaml ۲۶ منبع رایگان دارد، از جمله منابع اضافه‌ی Shadowsocks و V2Ray.

| فیلد | معنی |
|---|---|
| `name` | نام provider/فایل؛ باید یکتا باشد |
| `url` / `mirror_url` | آدرس اصلی + آینه jsDelivr (وقتی raw GitHub مسدود است) |
| `interval_seconds` | بازه‌ی رفرش همین منبع |
| `exclude_filter` | regex حذف نود برای همین منبع |
| `protocols` | فیلتر نوع لینک همین منبع، مثلاً `[vless, trojan]` |
| `default_protocol` | پروتکل خطوط ساده‌ی `host:port` این منبع |
| `label` / `ports` | برچسب اجباری پروتکل و فیلتر پورت (برای لیست‌های Privoxy/Burp) |
| `max_nodes` | سقف نود همین منبع (برای سبک‌ماندن health-check) |
| `enabled` | `false` = موقتاً این منبع را رد کن |

اگر `subscriptions:` خالی نباشد، جای `subscription:` تکی را می‌گیرد.

### بخش `protocols` — providerهای رایگان هر پروتکل + کانفیگ مستقل
| فیلد | معنی |
|---|---|
| `enabled` | پروتکل‌هایی که در `proto-<name>.yaml` جمع شوند (ss، vmess، vless، trojan، hysteria2، tuic، anytls، socks5، http، privoxy، burp، quic، pac) |
| `max_per_provider` | سقف نود هر `proto-*.yaml` (پیش‌فرض ۴۰۰) |
| `standalone` | لیست `{name, protocol, port, socks_port, strategy}` — یک پورت محلی برای هر پروتکل |

`reality` خودکار از زیرمجموعه‌ی نودهای VLESS دارای XTLS-Reality و `quic` از
نودهای Hysteria2/TUIC/`type=quic` ساخته می‌شود. `privoxy`/`burp` پروکسی‌های
HTTP با برچسب خودشان‌اند و `pac` از فایل‌های `FindProxyForURL` استخراج می‌شود.
پورت‌های پیش‌فرض مستقل 1101-1114 (mixed) و 2101-2114 (SOCKS5) هستند.

### بخش `web` — پنل وب Django
| فیلد | معنی |
|---|---|
| `host` | آدرس bind (پیش‌فرض `0.0.0.0`؛ برای فقط خود سرور `127.0.0.1`) |
| `port` | پورت TCP (پیش‌فرض `8009`؛ محدوده‌ی مجاز 1-65535 — عدد `80009` خارج از محدوده است، پس `8009` استفاده می‌شود) |
| `secret` | رزرو برای استقرار پشت reverse proxy |

اجرا: `./proxbox-cli web` یا `./web.sh` → `http://SERVER_IP:8009/`.
پنل وب سرورهای مرده را به‌صورت پیش‌فرض پنهان می‌کند؛ با تیک **Show dead
servers** (یا پارامتر `?include_dead=1` در `/api/servers`) می‌توانید آن‌ها را هم
ببینید. دکمه‌ها در پس‌زمینه همه‌ی منابع (یا یک پروتکل) را رفرش می‌کنند،
نودهای مرده/`>650ms` را حذف می‌کنند و سرورهای رایگان Shadowsocks / V2Ray را
کشف می‌کنند؛ ستون ID همان شناسه‌ی `./px ID` / `./sx ID` است.

### بخش `layers` و `chain_layers` — لایه‌های انتقال خارجی (اختیاری)
| فیلد | معنی |
|---|---|
| `layers.<name>.enabled` | `true` / `false` / `auto` (auto = اگر پورت محلی‌اش باز باشد فعال) |
| `layers.<name>.kind` | `socks5` / `auto` / `protocol` |
| `layers.<name>.server` / `port` | نقطه‌ی SOCKS محلی (Tor 9050، DNS 7300، V2Ray 10808) |
| `layers.<name>.listen_port` / `socks_port` | پورت‌های مستقل همان لایه (1151-1154 / 2151-2154) |
| `layers.<name>.port_offset` | کانفیگ ترکیبی از `task.port + port_offset` استفاده می‌کند (100/200/300/400) |
| `layers.<name>.start_command` | فرمان اختیاری برای `layers --start <name>` |
| `chain_layers` | مثلاً `[tor]` = برای هر task یک کانفیگ `-via-tor` هم ساخته شود |

برای ترکیب فقط یک task از `chain: [tor]` داخل همان task استفاده کنید.
لایه‌ها رایگان‌اند ولی به سرویس محلی خودشان نیاز دارند (پکیج Tor،
dnstt-client / slipstream، یا inbound SOCKS محلی xray/v2ray).

### بخش `general`
| فیلد | معنی |
|---|---|
| `listen` | آدرس bind پورت‌های پروکسی؛ پیش‌فرض `0.0.0.0` (IP سرور + loopback)؛ برای فقط خود سرور `127.0.0.1` |
| `log_level` | سطح لاگ mihomo: `debug/info/warning/error/silent` |
| `controller_host` / `controller_port` | آدرس REST API داخلی mihomo (برای list/switch/update) |
| `controller_secret` | رمز API — حتماً عوضش کنید |
| `health_check_url` | آدرس تست سلامت/تاخیر (از **داخل** نود تست می‌شود، پس مسدودبودنش در ایران مهم نیست) |
| `health_check_interval` | فاصله‌ی تست سلامت نودها (ثانیه) |

### بخش `fastest` — همیشه سرور با کمترین ms
| فیلد | معنی |
|---|---|
| `enabled` | اعمال سیاست پرسرعت‌ترین سرور (پیش‌فرض `true`) |
| `tolerance_ms` | `0` = به‌محض وجود نود سریع‌تر، سوییچ کن (تحمل `url-test`) |
| `lazy` | `false` = گروه‌های url-test هر بازه دوباره تست شوند، نه فقط هنگام استفاده |
| `stale_after_seconds` | بعد از این مدت، نود بدون تاخیر تازه دوباره تست می‌شود |
| `top_n` | چند سرور در `runtime/fastest.txt` و `fastest.yaml` بماند |
| `max_delay_ms` | سرورهای کندتر از این مقدار نادیده گرفته شوند (۰ = بی‌نهایت) |
| `replace_slower` | جایگزینی نود زنده ولی خیلی کند در گروه‌های select |
| `slower_margin_ms` | حداقل اختلاف ms برای جایگزینی یک نود زنده |
| `watchdog_minutes` | بازه‌ی کران‌جاب جایگزینی سرور مرده/کند (پیش‌فرض ۲ دقیقه) |

### بخش `prune` و `discovery` — حذف خودکار و کشف سرورهای رایگان
| فیلد | معنی |
|---|---|
| `prune.enabled` | حذف نودهای قطعی مرده/تایم‌اوت/`>650ms` (پیش‌فرض `true`) |
| `prune.after_refresh` / `after_run` / `after_test` | اجرای خودکار پس از رفرش، پایان فرمان یا تست سلامت |
| `prune.min_failures` | تعداد خطاهای تایم‌اوت تأییدشده برای حذف نود |
| `prune.max_remove_percent` | سقف ایمنی حذف در هر منبع (`0` = بدون سقف) |
| `prune.max_delay_ms` | حذف نودهای کندتر از این مقدار (سقف سخت 650ms؛ کمتر مجاز است) |
| `discovery.enabled` | فعال‌بودن کشف رایگان (پیش‌فرض `true`) |
| `discovery.max_ms` | بیشترین تأخیر TCP قابل‌قبول (پیش‌فرض/سقف **650ms**؛ کمتر مجاز) |
| `discovery.limit` | بیشترین تعداد سرور قابل‌قبول برای هر خانواده (پیش‌فرض 12) |
| `discovery.timeout` / `workers` | مهلت تست TCP (ثانیه) و تعداد تست‌های هم‌زمان |
| `discovery.shadowsocks_sources` | آدرس اشتراک عمومی یا لینک اشتراکی `ss://` |
| `discovery.v2ray_sources` | آدرس اشتراک عمومی یا لینک اشتراکی `vless://` / `vmess://` |
| `discovered.shadowsocks` / `discovered.v2ray` | بلوک مدیریت‌شده‌ی نوشته‌شده توسط `discover --apply`؛ هنگام بارگذاری با `static_proxies` ادغام می‌شود |

### بخش `tasks` — قلب شخصی‌سازی
هر task سه چیز می‌سازد: پورت محلی + گروه نود + کانفیگ proxychains.

| فیلد | معنی |
|---|---|
| `name` | اسم گروه/کانفیگ؛ نام فایل proxychains هم می‌شود: `runtime/proxychains/<name>.conf` |
| `port` | پورت محلی SOCKS5+HTTP (۱۰۲۴ تا ۶۵۵۳۵، تکراری نباشد) |
| `strategy` | `url-test` = خودکار سریع‌ترین نود سالم؛ `select` = انتخاب دستی با `switch` |
| `filter` | regex روی اسم نودها (کشور/شهر)؛ خالی = همه‌ی نودها |

### بخش `static_proxies`
سرورهای اختصاصی خودتان (مثلاً Shadowsocks سروری که خودتان ساخته‌اید). این‌ها داخل همه‌ی گروه‌های `select` ظاهر می‌شوند تا با `switch` قابل انتخاب باشند. مثال در خود فایل کامنت شده است.

> ⚠️ بعد از هر تغییر: `./proxbox-cli setup` و سپس `./proxbox-cli restart`

## ۹) گسترش پروژه — سناریوهای رایج

### ۹-۱) افزودن وظیفه‌ی جدید (مثلاً «کار ژاپنی» روی پورت 1084)
در settings.yaml داخل `tasks:` اضافه کنید:
```yaml
  - name: task4-japan
    port: 1084
    strategy: url-test
    filter: "(?i)japan|tokyo|osaka"
```
بعد: `./proxbox-cli setup && ./proxbox-cli restart` — حالا:
```bash
proxychains4 -f runtime/proxychains/task4-japan.conf curl -s https://api.ipify.org
```

### ۹-۲) افزودن سرور اختصاصی خودتان
در `static_proxies:` مثال را از کامنت خارج کنید و مشخصات سرور SS خودتان را بدهید. این سرور در گروه‌های select (مثل task3-manual) دیده می‌شود:
```bash
./proxbox-cli setup && ./proxbox-cli restart
./proxbox-cli switch task3-manual my-server-a
```

### ۹-۳) عوض کردن منبع اشتراک
`subscription.url` را به هر subscription سازگار با clash/base64 تغییر دهید (فایل‌های subscription سینگ‌باکس خام پشتیبانی نمی‌شوند؛ mihomo فرمت clash yaml یا base64 لینک‌ها را می‌فهمد). اگر نام provider را عوض کردید، در `proxbox/__init__.py` مقدار `PROVIDER_NAME` را هم همان کنید.

### ۹-۴) تغییر پورت‌ها / حذف task
کافی است در settings.yaml پورت را عوض کنید یا کل بلوک task را حذف کنید و setup+restart بزنید.

### ۹-۵) تغییر رمز API و secret
`controller_secret` را در settings.yaml عوض کنید؛ proxychains و بقیه‌ی چیزها تحت تاثیر نیستند (فقط CLI از همان secret استفاده می‌کند).

### ۹-۶) به‌روزرسانی باینری mihomo
```bash
./proxbox-cli stop
curl -fsSL https://api.github.com/repos/MetaCubeX/mihomo/releases/latest \
  | grep -m1 -oP '"tag_name":\s*"\K[^"]+'   # مثلا v1.19.35
curl -Lo /tmp/mihomo.gz "https://github.com/MetaCubeX/mihomo/releases/download/<VER>/mihomo-linux-amd64-<VER>.gz"
gunzip -cf /tmp/mihomo.gz > bin/mihomo && chmod +x bin/mihomo
sha256sum bin/mihomo | awk '{print $1}' > bin/mihomo.sha256
./proxbox-cli start
```
(یا ساده‌تر: `./install.sh --force-download`)

### ۹-۷) اجرا روی سرور arm64
باینری همراه فقط amd64 است؛ install.sh به‌طور خودکار نسخه‌ی `mihomo-linux-arm64` را در زمان نصب دانلود می‌کند.

### ۹-۸) اجرای `proxychains4` از هر پوشه‌ای (دستورهای جهانی)
`install.sh` یک رَپِر کوچک و میان‌برها را در `/usr/local/bin` (با sudo) یا
`~/.local/bin` لینک می‌کند. رَپِر مسیر نسبی `-f` را نسبت به ریشه‌ی پروژه حل
می‌کند و بعد باینری واقعی را صدا می‌زند؛ پس دیگر نیازی به `cd` نیست:

```bash
proxychains4 -f runtime/proxychains/task1-eu.conf curl -s https://api.ipify.org
proxychains4 -f task1-eu.conf curl -s https://api.ipify.org
proxychains4 --task task1-eu curl -s https://api.ipify.org
~/proxybox/proxychains4 -f runtime/proxychains/task1-eu.conf curl -s ...
px 1 curl -s https://api.ipify.org
proxbox configs
```

`--no-global` لینک‌ها را رد می‌کند؛ `./proxbox-cli shims` دوباره می‌سازد؛
`./uninstall.sh --shims-only` حذفشان می‌کند.

### ۹-۹) بروزرسانی خود ProxBox (settings حفظ می‌شود)
```bash
./update.sh                 # git pull + نصب مجدد + ری‌استارت
./update.sh --check         # فقط گزارش (exit 2 = بروزرسانی موجود است)
./update.sh --stash         # تغییرات محلی را stash کن، بروزرسانی، بازگردانی
./install.sh --update       # همان بروزرسان از داخل نصب‌کننده
./install.sh --refresh      # بازسازی همین نسخه، بدون git pull
./proxbox-cli upgrade --check
```

بروزرسان فقط fast-forward می‌کند. اگر working tree تغییر محلی داشته باشد
بدون `--stash` دست نمی‌زند و `settings.yaml` + `runtime/providers/` همیشه
حفظ می‌شوند. نصب‌کننده دپندنس‌های venv، کانفیگ‌های runtime، کران‌جاب‌ها،
unit سیستم‌دی و دستورهای جهانی را از نو می‌سازد.

### ۹-۱۰) دیدن سرعت (ms) همه‌ی کانفیگ‌ها
```bash
./proxbox-cli configs          # شناسه (پورت mixed)، socks، استراتژی، نود، ms — سریع‌ترین اول
./proxbox-cli configs --refresh
./proxbox-cli status           # پورت‌ها + نود + ms (سریع‌ترین اول)
./proxbox-cli sources          # منبع + سریع‌ترین نود + ms
./proxbox-cli test             # IP خروجی + زمان رفت‌وبرگشت (ms)
px -l | sx -l                  # اسنپ‌شات کانفیگ‌ها همراه ms (مرتب‌شده، با id)
```

## ۱۰) استفاده با proxychains4 — مثال‌های واقعی

```bash
# IP خروجی — از هر پوشه‌ای بعد از install.sh
proxychains4 -f runtime/proxychains/task1-eu.conf curl -s https://api.ipify.org
proxychains4 -f task1-eu.conf curl -s https://api.ipify.org
proxychains4 --task task1-eu curl -s https://api.ipify.org
~/proxybox/proxychains4 -f runtime/proxychains/task1-eu.conf curl -s ...

# کلون گیت
proxychains4 -f runtime/proxychains/task2-fastest.conf git clone https://github.com/org/repo.git

# pip
proxychains4 -f runtime/proxychains/task1-eu.conf pip install -r requirements.txt

# ssh به یک سرور مقصد
proxychains4 -f runtime/proxychains/task3-manual.conf ssh user@target.example

# یا میان‌بر پروژه:
./proxbox-cli run task1-eu -- curl -s https://api.ipify.org
```

### ۱۰-۱) میان‌برهای `px` و `sx`

`px` از **proxychains4** استفاده می‌کند (همه‌ی برنامه‌های داینامیک‌لینک را می‌گیرد).
`sx` از **پورت SOCKS5** همان task استفاده می‌کند (مناسب باینری‌های استاتیک Go و
ابزارهایی که `*_PROXY` را می‌شناسند).

```bash
./px -l                                  # جدول taskها و پورت‌ها
./px 1  curl -s https://api.ipify.org    # شماره‌ی task
./px task4-us curl -s https://api.ipify.org
./px 1085 git clone https://github.com/org/repo.git     # با شماره پورت
./sx 1  curl -s https://api.ipify.org    # مسیر SOCKS5
./sx task13-rotate wget https://example.com/file.zip    # IP چرخشی
```

میان‌برهای عددی داخل شل (بدون `./`):

```bash
source ./aliases.sh        # فقط همین شل را تغییر می‌دهد؛ ~/.bashrc دست نمی‌خورد
px1 curl -s https://api.ipify.org
sx5 curl -s https://api.ipify.org
pxip 12                    # IP خروجی task دوازدهم
```

همچنین فایل‌های اجرایی آماده در `bin/aliases/` ساخته می‌شوند (`px1`…`pxN` و
`sx1`…`sxN`)؛ بعد از `source ./aliases.sh` مستقیماً در `PATH` هستند.

### ۱۰-۲) استفاده با curl / git مستقیم روی SOCKS

```bash
curl --socks5-hostname 127.0.0.1:2081 https://api.ipify.org   # پورت SOCKS5 خالص
curl -x socks5h://127.0.0.1:2081 https://api.ipify.org
git -c http.proxy=socks5h://127.0.0.1:2081 clone https://github.com/org/repo.git
```

### ۱۰-۳) چند منبع اشتراک و Shadowsocks

- نودهای Shadowmere **خودشان Shadowsocks** هستند و mihomo نقش ss-client محلی را
  بازی می‌کند؛ برای همین نیازی به نصب `shadowsocks-libev` نیست.
- برای افزودن منبع دوم/سوم (تعداد نود و IP بیشتر)، بخش `subscriptions:` را در
  `settings.yaml` از کامنت خارج کنید. هر منبع provider جداگانه با آپدیت خودکار
  مخصوص خودش می‌شود.
- برای سرور Shadowsocks اختصاصی خودتان، بخش `shadowsocks:` را پر کنید؛ در همه‌ی
  گروه‌ها ظاهر می‌شود و با `./proxbox-cli switch` قابل انتخاب است.
- آپدیت منابع **خودکار** است: کران‌جابی که `install.sh` نصب می‌کند هر
  `interval_seconds` (پیش‌فرض ۳۰ دقیقه) `proxbox-cli update` را اجرا می‌کند؛
  منابع با پایتون دانلود و در `runtime/providers/*.yaml` کش می‌شوند و mihomo
  از همان فایل محلی می‌خواند (مقاوم در برابر تایم‌اوت و اختلال شبکه).
  دو کران‌جاب خودکار نصب می‌شود: رفرش منابع هر ۳۰ دقیقه و watchdog
  جایگزینی سرور مرده/کند هر ۲ دقیقه. نصب/حذف دستی:
  `./proxbox-cli autoupdate --install` / `./proxbox-cli autoupdate --remove`
  — وضعیت: `./proxbox-cli autoupdate`.
  برای آپدیت فوری: `./proxbox-cli update`.

محدودیت‌های proxychains4 (مستقل از این پروژه):
1. فقط برنامه‌های **داینامیک‌لینک** را می‌گیرد؛ باینری‌های استاتیک Go را نمی‌تواند.
2. UDP ندارد؛ DNS را از داخل تونل روی TCP حل می‌کند (`proxy_dns` فعال است).
3. برنامه‌هایی که خودشان SOCKS بلدند گزینه‌ی تمیزتری‌اند:
   `curl --socks5-hostname 127.0.0.1:1081 ...`، `git -c http.proxy=socks5://127.0.0.1:1081 ...`

## ۱۱) اجرا روی WSL2 — استفاده از ProxBox در ویندوز (FoxyProxy / پروکسی ویندوز)

**بله، می‌شود.** ProxBox بدون هیچ تغییری داخل WSL2 اجرا می‌شود و برنامه‌های
ویندوز می‌توانند مستقیماً از پورت‌های پروکسی آن استفاده کنند. mihomo به‌طور
پیش‌فرض روی `0.0.0.0` گوش می‌دهد، پس هم `127.0.0.1:<port>` و هم IP سرور/WSL
فعال است؛ قابلیت *localhost forwarding* در WSL2 (پیش‌فرض فعال) هم همان
`127.0.0.1:<port>` را از ویندوز قابل دسترس می‌کند. اگر نمی‌خواهید روی LAN باز
باشد `general.listen: "127.0.0.1"` بگذارید.

```
برنامه‌ی ویندوزی (FoxyProxy / مرورگر / curl.exe)
        │  127.0.0.1:1081   (localhost forwarding در WSL2)
        ▼
WSL2: شنونده‌ی mihomo روی 0.0.0.0:1081 ──► گروه task ──► نود عمومی
```

### ۱۱-۱) نصب و اجرا (داخل WSL)

ترمینال WSL (اوبونتو) را باز کنید و دقیقاً مثل یک لینوکس معمولی نصب کنید:

```bash
cd ~/proxbox
./install.sh            # یا: ./install.sh --no-systemd
./proxbox-cli status
```

> نکته: پروژه را داخل فایل‌سیستم خود WSL نگه دارید (`~/proxbox`). اجرا از
> مسیر `/mnt/c/...` یا `/mnt/d/...` هم کار می‌کند، ولی DrvFs بسیار کندتر است
> و مجوزها/بیت اجرایی یونیکس روی آن قابل اعتماد نیست. برای انتقال:
> `cp -r /mnt/d/Django/proxbox ~/proxbox && cd ~/proxbox && ./install.sh`.

تا زمانی که از پروکسی استفاده می‌کنید، دیسترو WSL باید روشن بماند.
`proxbox-cli start` پروسه‌ی mihomo را در پس‌زمینه اجرا می‌کند (یا اگر
systemd در WSL فعال باشد، unit سیستم‌دی را) و همین پروسه باعث زنده‌ماندن
دیسترو می‌شود. بعد از هر ری‌استارت ویندوز دوباره اجرا کنید:

```powershell
wsl.exe -d Ubuntu -- bash -lc "cd ~/proxbox && ./proxbox-cli start"
```

اختیاری برای اجرای خودکار هنگام ورود به ویندوز: Task Scheduler → Create Task →
Trigger «At log on» → Action «Start a program»: برنامه
`C:\Windows\System32\wsl.exe` و آرگومان‌ها
`-d Ubuntu -- bash -lc "cd ~/proxbox && ./proxbox-cli start"`
(به‌جای `Ubuntu` نامی را بگذارید که `wsl.exe -l -v` نشان می‌دهد).

### ۱۱-۲) تست از ویندوز (قبل از تنظیم FoxyProxy)

```powershell
curl.exe -x http://127.0.0.1:1081 https://api.ipify.org
curl.exe --socks5-hostname 127.0.0.1:2081 https://api.ipify.org
```

هر دو IP باید IP خروجی همان task باشند و با IP واقعی شما فرق کنند. اگر این
دستورها کار نکردند، اول مشکل شبکه‌ی WSL را حل کنید (بند ۱۱-۵)، نه FoxyProxy.

### ۱۱-۳) FoxyProxy (پیشنهادی)

برای هر taskی که لازم دارید یک پروکسی اضافه کنید. از پورت mixed
(`1081` تا `1095`) یا پورت اختصاصی SOCKS5 (`2081` تا `2095`) استفاده کنید:

| فیلد | مقدار |
|---|---|
| Title | `ProxBox task1-eu` |
| Proxy type | `HTTP` (پیشنهادی) یا `SOCKS5` |
| Host / IP | `127.0.0.1` |
| Port | `1081` (mixed) — یا `2081` برای SOCKS5 خالص |

- **نوع HTTP روی پورت mixed** ساده‌ترین حالت است: مرورگر آدرس کامل را
  می‌فرستد، پس DNS داخل تونل و توسط mihomo حل می‌شود (بدون نشتی DNS).
- اگر **SOCKS5** را انتخاب کردید و نسخه‌ی FoxyProxy شما گزینه‌ی remote DNS
  دارد (`Use SOCKS5 for DNS` / remote DNS)، آن را فعال کنید؛ وگرنه HTTP بهتر است.
- الگوی URL را روی `*` (همه‌ی سایت‌ها) بگذارید یا به دامنه‌های خاص محدود کنید.
- برای taskهای دیگر/مناطق دیگر همین کار را تکرار کنید (مثلاً `task4-us` → پورت `1084`).

### ۱۱-۴) پروکسی سیستمی ویندوز

پروکسی داخلی ویندوز فقط HTTP/HTTPS را پشتیبانی می‌کند (SOCKS ندارد):

- Settings → Network & Internet → Proxy → Manual proxy setup → On،
  آدرس `127.0.0.1` و پورت `1081`.
- برای سرویس‌هایی که از WinHTTP استفاده می‌کنند:
  `netsh winhttp set proxy 127.0.0.1:1081`
  (برای برگرداندن: `netsh winhttp reset proxy`).
- برنامه‌هایی که پروکسی سیستمی را نادیده می‌گیرند (فایرفاکس با تنظیمات خودش،
  بسیاری از ابزارهای خط فرمان) باید خودشان به پورت اشاره کنند، مثلاً در
  PowerShell: `$env:HTTPS_PROXY="http://127.0.0.1:1081"`.

### ۱۱-۵) عیب‌یابی شبکه‌ی WSL

| علامت | راه‌حل |
|---|---|
| `curl.exe` به `127.0.0.1:1081` وصل نمی‌شود | مطمئن شوید `%UserProfile%\.wslconfig` شامل `[wsl2]` و `localhostForwarding=true` است، سپس `wsl --shutdown` و دوباره دیسترو را بالا بیاورید |
| در WSL پورت باز است ولی ویندوز نمی‌تواند استفاده کند | ممکن است ویندوز آن پورت را رزرو کرده باشد (Hyper-V): `netsh interface ipv4 show excludedportrange protocol=tcp` — پورت task را در settings.yaml عوض کنید و `setup && restart` بزنید |
| اول کار می‌کند، بعداً قطع می‌شود | دیسترو خاموش شده است (آخرین پروسه بسته شده / `wsl --shutdown`)؛ دوباره ProxBox را start کنید یا از تسک ورود ویندوز استفاده کنید |
| می‌خواهید به‌جای localhost از IP خود WSL استفاده کنید | `wsl.exe hostname -I` → پیش‌فرض `general.listen: "0.0.0.0"` همان را bind می‌کند؛ همان IP را به‌عنوان Host در FoxyProxy وارد کنید. در فایروال محدود کنید یا برای فقط loopback `general.listen: "127.0.0.1"` بگذارید |
| برنامه‌های UDP / HTTP3 درست کار نمی‌کنند | localhost forwarding در WSL2 فقط **TCP** است؛ مرورگر از طریق FoxyProxy/HTTP مشکلی ندارد، ولی UDP خام روی `127.0.0.1` فوروارد نمی‌شود |

> `proxychains4` و `./px` و `./sx` و `proxbox-cli run` فقط **داخل WSL** کار
> می‌کنند (به LD_PRELOAD و متغیرهای محیطی یونیکس وابسته‌اند). در ویندوز از
> FoxyProxy، پروکسی سیستمی، یا `curl.exe` و `*_PROXY` با همان پورت استفاده کنید.

## ۱۲) عیب‌یابی

| علامت | دلیل/راه‌حل |
|---|---|
| لاگ: `provider update failed` یا `403` | UA مرورگر در `subscription.user_agent` را دقیقاً نگه دارید؛ در بدترین حالت `mirror_url` را به‌جای `url` بگذارید |
| پورتی گوش نمی‌دهد | `./proxbox-cli status` و `tail -50 logs/mihomo.log` — معمولا YAML نامعتبر یا پورت تکراری |
| `test` همه FAILED | سرور شما ممکن است برای نودهای پابلیک مسدود باشد؛ `filter` را روی کشور دیگری بگذارید و restart کنید |
| `switch` خطا | فقط گروه‌های `select` قابل سوئیچ‌اند؛ اسم نود را با `./proxbox-cli list -v` دقیق کپی کنید |
| گروه `select` خطای TLS می‌دهد | نود انتخاب‌شده مرده است؛ `./proxbox-cli pick task3-manual` یا `./proxbox-cli pick` برای همه |
| `px`/`sx` می‌گوید unknown task | `./px -l` را بزنید؛ شاید task جدید را هنوز `setup` نکرده‌اید |
| پورت‌های جدید باز نشدند | `./proxbox-cli setup && ./proxbox-cli restart` (یا `sudo systemctl restart proxbox`) |
| install.sh خطای venv | `sudo apt install python3-venv` و اجرای دوباره |
| سرویس systemd بالا نمی‌آید | `journalctl -u proxbox -e` — شاید پوشه‌ی پروژه را جابه‌جا کرده‌اید؛ دوباره `sudo ./install.sh` بزنید |
| بعد از جابه‌جایی پوشه پروژه | `sudo ./uninstall.sh --yes && sudo ./install.sh` (unit سیستم‌دی مسیر مطلق دارد) |
| `proxychains4` از پوشه‌ی دیگر می‌گوید config not found | `./proxbox-cli shims` (یا `./install.sh --shims-only`) را اجرا کنید؛ `--no-global` عمداً لینک‌ها را رد می‌کند |
| `proxychains4` هنوز همان باینری apt است | `hash -r` بزنید یا شل جدید باز کنید؛ `command -v proxychains4` باید `/usr/local/bin` یا `~/.local/bin` را نشان دهد |
| `upgrade` از pull کردن امتناع می‌کند | تغییرات محلی را commit کنید یا `./update.sh --stash` بزنید |
| `configs` مقدار `ms n/a` نشان می‌دهد | mihomo خاموش است یا نود هنوز history سلامت ندارد؛ `./proxbox-cli start` و بعد `./proxbox-cli configs --refresh` |

## ۱۳) امنیت و هشدارها

- نودهای سایتمر **پابلیک** و از مردم دنیا هستند: اپراتور نود ترافیک شما را می‌بیند و ممکن است لاگ کند. برای مرور عمومی/تست/کرال مناسب‌اند؛ **هرگز پسورد، بانک، لاگین حساس از آن‌ها رد نکنید.**
- پورت‌های پروکسی به‌طور پیش‌فرض روی `0.0.0.0` (IP سرور + loopback) bind
  می‌شوند و احراز هویت ندارند: در فایروال فقط شبکه‌های مورد اعتماد را باز
  بگذارید، یا برای فقط لوکال `general.listen: "127.0.0.1"` بگذارید.
- `controller_secret` را عوض کنید (REST API فقط روی loopback است، ولی رمز عادت خوبی است).
- نودهای رایگان مکرراً می‌میرند — همان چیزی که url-test + آپدیت هر ساعتی خودکار هندل می‌کند.

## ۱۴) حذف کامل

```bash
./uninstall.sh                # سوال می‌کند
./uninstall.sh --yes          # بدون سوال
./uninstall.sh --shims-only   # فقط دستورهای جهانی/سیم‌لینک‌ها حذف شوند
```
حذف‌کننده همچنین شیم‌های `/usr/local/bin` یا `~/.local/bin`، سیم‌لینک‌های
`~/proxbox` و `~/proxybox` و بلوک PATH که خودش اضافه کرده را پاک می‌کند.
پکیج apt سیستمی `proxychains4` عمداً باقی می‌ماند (ابزار بی‌ضرر است)؛ حذفش: `sudo apt purge proxychains4`.

## ۱۵) سوالات متداول

**چرا mihomo و نه sing-box/Xray؟** mihomo پشتیبانی بومی از `proxy-providers` با آپدیت دوره‌ای و health-check دارد؛ دقیقاً همان «subscription خودکار بدون ویرایش JSON» که هدف پروژه بود. sing-box برای این قابلیت به اسکریپت تبدیل خارجی نیاز داشت.

**آیا می‌توانم چند subscription داشته باشم؟** بله — کافی است در `settings.yaml`
زیر `subscriptions:` چند منبع بنویسید (هر کدام provider مستقل + مشارکت در
پروتکل‌ها). فایل پیش‌فرض ۲۶ منبع رایگان دارد؛ بدون تغییر کد، فقط
`./proxbox-cli setup` را اجرا کنید.

**مصرف منابع؟** mihomo با چند صد نود و health-check حدوداً 30–120MB RAM
می‌گیرد؛ روی هر VPS کوچکی راحت اجرا می‌شود. سقف‌های
`protocols.max_per_provider` و `subscriptions[].max_nodes` مصرف را کنترل می‌کنند.

## ۱۶) پروتکل‌ها و لایه‌های رایگان + اجرای کاملاً آفلاین

همه چیز رایگان است؛ هیچ اکانت یا سرور پولی لازم نیست. لایه‌های انتقال اختیاری
(Tor، تونل DNS، V2Ray) و providerهای هر پروتکل به‌طور خودکار از منابع رایگان
ساخته می‌شوند.

**providerهای پروتکل و کانفیگ‌های مستقل**

هر منبع به خانواده‌های `ss`، `vmess`، `vless`، `v2ray`، `trojan`، `hysteria2`،
`tuic`، `anytls`، `socks5`، `socks`، `mixed`، `http`، `privoxy`، `burp`، `quic`
و `pac` تجزیه و در `runtime/providers/proto-<name>.yaml` تجمیع می‌شود. نودهای VLESS
دارای XTLS-Reality در `proto-reality.yaml` هم کپی می‌شوند — پروتکلی مقاوم‌تر
در برابر DPI. هر پروتکل کانفیگ مستقل با پورت خودش دارد:

| کانفیگ | mixed | SOCKS5 | پروتکل |
|---|---|---|---|
| `proto-reality` | 1101 | 2101 | VLESS + XTLS-Reality (مقاوم به DPI) |
| `proto-vless` | 1102 | 2102 | VLESS |
| `proto-hysteria2` | 1103 | 2103 | Hysteria2 (QUIC/UDP) |
| `proto-vmess` | 1104 | 2104 | VMess |
| `proto-trojan` | 1105 | 2105 | Trojan |
| `proto-ss` | 1106 | 2106 | Shadowsocks |
| `proto-anytls` | 1107 | 2107 | AnyTLS |
| `proto-tuic` | 1108 | 2108 | TUIC |
| `proto-socks5` / `proto-socks` / `proto-mixed` | 1114 / 1116 / 1117 | 2114 / 2116 / 2117 | استخرهای SOCKS5 / SOCKS / mixed |
| `proto-v2ray` | 1115 | 2115 | خانواده‌ی V2Ray (VLESS + VMess) |

```bash
./proxbox-cli protocols          # تعداد نود + سریع‌ترین نود هر پروتکل (ms)
./proxbox-cli protocols --test   # تست مجدد سلامت و رتبه‌بندی
./proxbox-cli configs            # همه‌ی کانفیگ‌ها از جمله proto-* + نود + ms
```

**لایه‌های انتقال خارجی**

| لایه | نقطه‌ی پیش‌فرض | نیازمندی رایگان |
|---|---|---|
| `tor` | `127.0.0.1:9050` | `sudo apt install tor` |
| `dnstunnel` | `127.0.0.1:7300` | پل SOCKS از `dnstt-client` / `slipstream` |
| `v2ray` | `127.0.0.1:10808` | inbound SOCKS محلی `xray`/`v2ray` |

هر لایه هم **مستقل** استفاده می‌شود (`layer-tor` روی 1151/2151 و ...) و هم
**ترکیبی با همه‌ی کانفیگ‌ها**: با `chain_layers` پیش‌فرض
`[tor, dnstunnel, v2ray]`، به‌محض بالا آمدن سرویس محلی، برای هر task کانفیگ‌هایی
مثل `task1-eu-via-tor` و `proto-reality-via-v2ray` ساخته می‌شود؛ هر کدام پورت
mixed/SOCKS و ms مستقل خودش را در `configs` دارد.

```bash
./proxbox-cli layers                 # نقطه‌ی اتصال، باز/بسته، ms، تعداد کانفیگ ترکیبی
./proxbox-cli layers --start tor     # اجرای layers.tor.start_command
./proxbox-cli selftest               # منابع + پروتکل‌ها + لایه‌ها + IP خروجی
```

روش زنجیره‌کردن: mihomo اجازه‌ی `dialer-proxy` روی گروه پروکسی را نمی‌دهد؛
بنابراین ProxBox یک provider همراه (`<provider>__<layer>`) می‌سازد که به همان
فایل نودها اشاره می‌کند ولی `dialer-proxy: layer-<name>` دارد. گروه
`<task>-via-<layer>` فقط از همان providerهای همراه استفاده می‌کند. این روش با
`mihomo -t` و تست واقعی IP خروجی اعتبارسنجی شده است.

**نصب و اجرای آفلاین**

```bash
./install.sh --offline                 # seeds/providers + venv موجود
./proxbox-cli setup --offline          # بازسازی کانفیگ‌ها فقط از کش محلی
./proxbox-cli update --offline         # بارگذاری مجدد کش در mihomo
./proxbox-cli seed --export --limit 80 # ذخیره‌ی کش فعلی در seeds/
./proxbox-cli seed --restore           # بازگرداندن seeds به runtime/providers/
```

برای اجرای آفلاین به `bin/mihomo`، `./venv` (python + PyYAML) و فایل‌های
`seeds/providers/*.yaml` خودتان نیاز دارید (مخزن داده‌ی نودهای دریافت‌شده را
منتشر نمی‌کند). بقیه‌ی فایل‌ها با `setup --offline` محلی ساخته می‌شوند.
نودهای رایگان منقضی می‌شوند، پس seed را یک کش شروع در نظر بگیرید و هر زمان
اینترنت داشتید تازه‌اش کنید.

## ۱۷) کشف رایگان، حذف خودکار و فیلتر سرورهای مرده در پنل

### کشف رایگان Shadowsocks / V2Ray

بخش `discovery:` در `settings.yaml` آدرس اشتراک‌های عمومی (یا لینک‌های
اشتراکی تکی) را زیر `shadowsocks_sources` و `v2ray_sources` نگه می‌دارد. کشف
آن‌ها را دریافت می‌کند، نودهای Shadowsocks و خانواده‌ی V2Ray (`vless`/`vmess`)
را پارس می‌کند، هر کاندید را با TCP تست می‌کند، سرورهای قابل‌دسترس با تأخیر
کمتر یا مساوی `max_ms` (پیش‌فرض و سقف سخت **650ms**) را نگه می‌دارد و
سریع‌ترین‌های هر خانواده را تا سقف `limit` ذخیره می‌کند.

```bash
./proxbox-cli discover --status             # منابع تنظیم‌شده + تعداد ذخیره‌شده
./proxbox-cli discover --apply              # تست و ذخیره‌ی سرورهای پذیرفته‌شده
./proxbox-cli discover --dry-run            # فقط تست (بدون تغییر settings)
./proxbox-cli discover --kind v2ray --apply # فقط یک خانواده (ss/vless/vmess هم قبول است)
./proxbox-cli discover --apply --json       # خروجی ماشین‌خوان
```

با `--apply` دیکشنری‌های کامل پروکسی mihomo در بلوک مدیریت‌شده‌ی
`discovered:` (`discovered.shadowsocks` و `discovered.v2ray`) نوشته می‌شوند و
کامنت‌های بقیه‌ی `settings.yaml` دست‌نخورده می‌مانند. `load_settings` آن‌ها را
در `static_proxies` ادغام می‌کند، متادیتای کشف (`latency_ms`، `source`،
`free` و ...) را حذف می‌کند و اندپوینت‌های تکراری را یکتا می‌کند. اگر دریافت
یک منبع شکست بخورد، ورودی‌های قبلی همان بخش حفظ می‌شوند؛ اجرای جزئی (مثلاً
فقط `v2ray`) بخش دیگر را پاک نمی‌کند. کانفیگ‌ها بازسازی و در صورت روشن‌بودن
mihomo ری‌لود می‌شود.

در پنل Django (`./proxbox-cli web`) پنل کشف تعداد منابع، تعداد ذخیره‌شده‌ها،
سقف‌ها و نتیجه‌ی آخرین اجرا را نشان می‌دهد و دکمه‌های **Discover & apply** و
**Probe only** با `POST /api/discovery` کار می‌کنند. وضعیت از
`GET /api/discovery/status` و بدنه‌ی `/api/servers` هم در دسترس است.

### حذف خودکار نودهای مرده / `>650ms`

سیاست سخت تأخیر **650ms** است: نودهای مرده و سرورهای کندتر از 650ms هرگز
قابل‌استفاده حساب نمی‌شوند. بخش `prune:` حذف خودکار را پس از رفرش منابع،
اجرای فرمان‌ها و تست سلامت کنترل می‌کند (`min_failures`، سقف اختیاری
`max_remove_percent` و `max_delay_ms` که به 650ms محدود می‌شود). نودهای تست‌نشده
می‌مانند. حذف، کش providerهای منبع، providerهای پروتکل، `runtime/fastest.*`،
کانفیگ mihomo را بازسازی و mihomo را خودکار ری‌لود می‌کند.

```bash
./proxbox-cli prune                 # حذف فوری مرده/تایم‌اوت/>650ms
./proxbox-cli prune --dry-run       # فقط پیش‌نمایش
./proxbox-cli prune --healthcheck   # اول تست سلامت تازه
./proxbox-cli maintain              # اصلاح سیاست سریع‌ترین نود در گروه‌های select
```

پنل وب `GET /api/prune` و `POST /api/prune` (`{"dry_run": true}` یا
`{"healthcheck": true}`) را با وضعیت زنده ارائه می‌دهد.

### فیلتر سرورهای مرده در پنل

`GET /api/servers` به‌صورت پیش‌فرض ردیف‌هایی با وضعیت `dead` را پنهان می‌کند؛
سرورهای زنده و ناشناخته/تست‌نشده قابل مشاهده می‌مانند. با
`include_dead=1` (یا `show_dead=true`) سرورهای مرده هم برمی‌گردند. پاسخ شامل
`total_servers`، `all_servers`، `hidden_dead` و `include_dead` است و خلاصه‌ی
کارت هر پروتکل همچنان تعداد کل/زنده را دارد. در رابط وب تیک **Show dead
servers** کوئری API را تغییر می‌دهد.

### تست‌ها

```bash
venv/bin/python -m unittest discover -s tests -v
```
