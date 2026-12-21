# آموزش صفر تا صد ProxBox — از اکسترکت تا پروکسی واقعی

این سند قدم‌به‌قدم است. اطلاعات فنی تک‌تک فایل‌ها در `README.fa.md` آمده؛ این‌جا
فقط مسیر عملی را طی می‌کنیم.

> مفروضات: Ubuntu Server (فقط ترمینال)، نام کاربری عادی، دسترسی sudo (برای نصب
> proxychains4 و سرویس systemd اختیاری ولی توصیه‌شده).

---

## گام ۰ — بعد از نصب (چیزی که install.sh انجام داد)

`./install.sh` این‌ها را برای شما انجام داده است:

1. باینری mihomo داخل `bin/` با sha256 اعتبارسنجی شد.
2. محیط ایزوله‌ی پایتون در `venv/` ساخته شد و دپندنس‌ها فقط همان‌جا نصب شدند.
3. کانفیگ‌ها از `settings.yaml` تولید شدند: `runtime/config.yaml` و سه کانفیگ proxychains.
4. `proxychains4` در صورت نبود نصب شد.
5. اگر با sudo اجرا کرده بودید: سرویس systemd نصب و فعال شد (اجرای خودکار پس از ریبوت).
6. دستورهای جهانی (`proxychains4`، `px`، `sx`، `proxbox` و ...) و سیم‌لینک‌های
   سازگاری `~/proxbox` و `~/proxybox` نصب شدند، پس از **هر پوشه‌ای** کار می‌کنند.
7. mihomo اجرا شد، همه‌ی منابع رایگان settings.yaml (پیش‌فرض ۲۶ منبع، شامل
   منابع اضافه‌ی Shadowsocks/V2Ray) دانلود شد، providerهای هر پروتکل ساخته شد،
   حذف خودکار نودهای مرده/`>650ms` اجرا شد و تست اولیه گرفته شد.

اگر هنوز نصب نکرده‌اید: `./install.sh` (یا `sudo ./install.sh`).

## گام ۱ — ببینید همه‌چیز سالم است

```bash
./proxbox-cli status        # پورت‌ها + نود فعلی + سرعت (ms)، سریع‌ترین اول
./proxbox-cli configs       # همه‌ی کانفیگ‌ها + نود + سرعت (ms)
./proxbox-cli doctor
./proxbox-cli test          # IP خروجی + زمان رفت‌وبرگشت (ms)
```

`configs` فایل‌های `runtime/configs.tsv` و `runtime/configs.json` را می‌نویسد؛
`px -l` و `sx -l` همین اسنپ‌شات را می‌خوانند، پس جدول میان‌برها هم نود فعلی و
سرعت ms را نشان می‌دهد، مرتب‌شده بر اساس ms (سریع‌ترین اول) و همراه id تسک
برای `px`/`sx` (`configs --refresh` سرعت را همین حالا دوباره تست می‌کند).

انتظار: هر سه پورت `listening`؛ در `test` باید IP خروجی هر task با IP مستقیم
سرور فرق کند. مثال واقعی از تست این پروژه:

```
direct (no proxy) : 8.212.10.159     ← IP واقعی سرور
task1-eu  (:1081) : 167.17.64.22     ← نود فرانسه
task2-fastest (:1082) : 172.237.13.73
task3-manual (:1083) : 151.241.19.29 ← نود امارات
```

## گام ۲ — اولین استفاده از proxychains4

```bash
proxychains4 -f runtime/proxychains/task1-eu.conf curl -s https://api.ipify.org
```

باید همان IP که `./proxbox-cli test` برای task1 نشان داد را ببینید.

دستور بالا بعد از `install.sh` از **هر پوشه‌ای** کار می‌کند (رَپِر مسیر نسبی
`-f` را نسبت به ریشه‌ی پروژه حل می‌کند). این‌ها هم مجازند:

```bash
proxychains4 -f task1-eu.conf curl -s https://api.ipify.org
proxychains4 --task task1-eu curl -s https://api.ipify.org
~/proxybox/proxychains4 -f runtime/proxychains/task1-eu.conf curl -s ...
proxychains4 --help-tasks          # جدول taskها
```

> نکته: `-f` یعنی «از این کانفیگ استفاده کن»؛ فایل `/etc/proxychains4.conf`
> سیستم شما هیچ‌وقت تغییر نمی‌کند — رَپِر فقط مسیر نسبی را حل می‌کند و بعد
> باینری واقعی `/usr/bin/proxychains4` را `exec` می‌کند.

## گام ۳ — الگوی استفاده برای «هر کار، یک سرور»

برای هر کار، فقط فایل کانفیگ همان task را بدهید:

```bash
# کلون گیت از مسیر اروپا
proxychains4 -f runtime/proxychains/task1-eu.conf git clone https://github.com/org/repo.git

# pip از مسیر سریع‌ترین نود
proxychains4 -f runtime/proxychains/task2-fastest.conf pip install -r requirements.txt

# ssh به مقصد از مسیر دستی
proxychains4 -f runtime/proxychains/task3-manual.conf ssh user@target.example

# یا میان‌بر خود پروژه (نیازی به یادآوری مسیر نیست):
./proxbox-cli run task2-fastest -- curl -s https://api.ipify.org
```

میان‌برهای داخلی (۱۵ task آماده؛ شماره‌ی task یا نام/پورت آن را بدهید):

```bash
./px -l                                   # لیست taskها
./px 1 curl -s https://api.ipify.org      # proxychains4
./sx 1 curl -s https://api.ipify.org      # SOCKS5
source ./aliases.sh                       # px1..pxN و sx1..sxN در همین شل
px4 curl -s https://api.ipify.org         # task4-us
```

اگر برنامه‌ای خودش SOCKS بلد است، مستقیم به پورت وصلش کنید:

```bash
curl --socks5-hostname 127.0.0.1:1081 https://api.ipify.org
git -c http.proxy=socks5://127.0.0.1:1081 clone ...
```

## گام ۳ب — پروتکل‌ها و لایه‌های رایگان

کانفیگ‌های پروتکلی برای `ss`، `vmess`، `vless`، `v2ray`، `trojan`، `hysteria2`،
`tuic`، `anytls`، `socks5`، `socks`، `mixed`، `http`، `privoxy`، `burp`، `quic`،
`pac` و زیرمجموعه‌ی `reality` به‌طور خودکار ساخته می‌شوند:

```bash
./proxbox-cli protocols          # تعداد نود + سریع‌ترین نود/ms هر پروتکل
./proxbox-cli configs            # proto-reality (:1101)، proto-vless (:1102) و ...
curl -x http://127.0.0.1:1101 https://api.ipify.org   # Reality (مقاوم به DPI)
```

سه لایه‌ی اختیاری Tor، تونل DNS و inbound SOCKS محلی V2Ray/Xray هم مستقل و هم
ترکیبی با همه‌ی تسک‌ها کار می‌کنند:

```bash
./proxbox-cli layers                 # نقطه‌ی اتصال، باز/بسته، ms، تعداد کانفیگ ترکیبی
./proxbox-cli layers --start tor     # اگر start_command تنظیم کرده باشید
./proxbox-cli selftest               # منابع + پروتکل‌ها + لایه‌ها + IP خروجی
```

با `layers.tor.enabled: auto` (پیش‌فرض) و Tor روشن روی `:9050`، دستور `setup`
کانفیگ‌های `task1-eu-via-tor`، `proto-reality-via-tor` و ... را هر کدام با پورت
و ms مستقل می‌سازد. لایه‌های نصب‌نشده با خیال راحت نادیده گرفته می‌شوند.
جدول پورت‌ها و روش راه‌اندازی لایه‌ها در بخش ۱۶ فایل README است.

### گام ۳ج — کشف رایگان، حذف خودکار و فیلتر پنل

سرورهای رایگان Shadowsocks / V2Ray را از منابع عمومی تنظیم‌شده کشف کنید یا
نودهای مرده/`>650ms` را دستی حذف کنید:

```bash
./proxbox-cli discover --status      # منابع تنظیم‌شده و تعداد ذخیره‌شده
./proxbox-cli discover --apply       # دریافت/تست سرورهای <=650ms و ذخیره
./proxbox-cli discover --dry-run     # فقط تست، بدون تغییر settings
./proxbox-cli prune --dry-run        # پیش‌نمایش حذف مرده/تایم‌اوت/>650ms
./proxbox-cli prune                  # پاک‌سازی فوری کش providerها
```

نتیجه‌ی کشف در بلوک مدیریت‌شده‌ی `discovered:` فایل `settings.yaml` ذخیره
می‌شود، هنگام بارگذاری با `static_proxies` ادغام می‌شود و با بازسازی کانفیگ‌ها
بارگذاری می‌گردد. پنل Django (`./proxbox-cli web`) دکمه‌های کشف/حذف دارد و
سرورهای مرده را به‌صورت پیش‌فرض پنهان می‌کند؛ برای دیدن آن‌ها تیک **Show dead
servers** را بزنید یا `/api/servers?include_dead=1` را صدا بزنید.

## گام ۴ — انتخاب دستی نود (گروه select)

```bash
./proxbox-cli list -v                        # دیدن همه نودها
./proxbox-cli switch task3-manual "🇯🇵 Tokyo, 13, Japan-46"
./proxbox-cli test                           # ببین IP عوض شد؟
```

(نام نود را دقیقاً از خروجی `list -v` کپی کنید — فقط گروه‌های `select` قابل
سوئیچ‌اند؛ گروه‌های `url-test` خودشان بهترین نود را انتخاب می‌کنند.)

## گام ۵ — آپدیت و نگهداری

| کار | فرمان |
|---|---|
| دیدن سریع‌ترین سرورها همراه ms | `./proxbox-cli fastest` |
| تست دوباره و نمایش ۲۵ سرور برتر | `./proxbox-cli fastest -n 25 --refresh` |
| اتصال سریع‌ترین سرور به یک task | `./proxbox-cli fastest --pick task2-fastest --index 1` |
| جایگزینی فوری سرورهای مرده/کند | `./proxbox-cli maintain` |
| حذف نودهای مرده/تایم‌اوت/>650ms | `./proxbox-cli prune` (خودکار بعد از رفرش/اجرا/تست) |
| کشف رایگان Shadowsocks/V2Ray | `./proxbox-cli discover --apply` |
| وضعیت منابع کشف | `./proxbox-cli discover --status` |
| دیدن همه‌ی کانفیگ‌ها + نود + ms | `./proxbox-cli configs` |
| تعداد نود و سریع‌ترین ms هر پروتکل | `./proxbox-cli protocols` |
| وضعیت لایه‌ها (Tor/تونل DNS/V2Ray) | `./proxbox-cli layers` |
| تست کامل سرتاسری | `./proxbox-cli selftest --quick` |
| اجرا بدون اینترنت | `./proxbox-cli setup --offline` |
| ذخیره‌ی کش آفلاین | `./proxbox-cli seed --export --limit 80` |
| تست مجدد سرعت همین حالا | `./proxbox-cli configs --refresh` |
| آپدیت فوری subscription | `./proxbox-cli update` |
| بروزرسانی خود ProxBox | `./update.sh` / `./install.sh --update` |
| بازسازی بدون git pull | `./install.sh --refresh` |
| فقط بررسی بروزرسانی | `./update.sh --check` (exit 2 = بروزرسانی هست) |
| نصب آپدیت خودکار (کران) | `./proxbox-cli autoupdate --install` |
| وضعیت آپدیت خودکار | `./proxbox-cli autoupdate` |
| لیست منابع و تعداد نود | `./proxbox-cli sources` |
| ری‌استارت | `./proxbox-cli restart` |
| لاگ زنده | `tail -f logs/mihomo.log` |
| تست کامل سلامت | `./proxbox-cli doctor` |
| پیش‌نمایش نودهای اشتراک | `./proxbox-cli list-sources` |

آپدیت خودکار منابع با کران‌جاب هر ۳۰ دقیقه انجام می‌شود (بازه در
`settings.yaml` → `subscription.interval_seconds` قابل تغییر است) و لاگ آن در
`logs/autoupdate.log` است.

## گام ۶ — شخصی‌سازی: افزودن task جدید (مثال: ژاپن)

1. `settings.yaml` را باز کنید؛ در انتهای بخش `tasks:` اضافه کنید:
   ```yaml
   - name: task4-japan
     port: 1084
     strategy: url-test
     filter: "(?i)japan|tokyo|osaka"
   ```
2. `./proxbox-cli setup && ./proxbox-cli restart`
3. استفاده: `proxychains4 -f runtime/proxychains/task4-japan.conf curl -s https://api.ipify.org`

همین الگو برای هر کشور/منطقه/کار دیگر تکرار می‌شود.

## گام ۷ — افزودن سرور اختصاصی خودتان

در settings.yaml بخش `static_proxies:` مثال را از کامنت درآورید:

```yaml
static_proxies:
  - name: my-server-a
    type: ss
    server: 1.2.3.4
    port: 8388
    cipher: chacha20-ietf-poly1305
    password: "STRONG-PASSWORD"
```

سپس `setup && restart`. سرور شما داخل گروه‌های select (مثل task3-manual) ظاهر
می‌شود: `./proxbox-cli switch task3-manual my-server-a`

> سرور اختصاصی خودتان می‌سازید؟ روی سرور مقصد: `sudo apt install shadowsocks-libev`
> و کانفیگ `/etc/shadowsocks-libev/config.json` با method امن مثل
> `chacha20-ietf-poly1305`.

## گام ۸ — رفتن به سراغ مشکلات

| مشکل | راه‌حل |
|---|---|
| 403 در دانلود subscription | `user_agent` مرورگر را در settings.yaml تغییر ندهید؛ یا `mirror_url` را جای `url` بگذارید |
| همه‌ی نودها timeout | IP سرور شما برای نودهای پابلیک مسدود است؛ `filter` را عوض کنید |
| پورت گوش نمی‌دهد | `tail -50 logs/mihomo.log` + چک YAML و تکراری‌نبودن پورت |
| proxychains خروجی نمی‌دهد | `quiet_mode` را در قالب `templates/proxychains.conf.tmpl` موقتاً حذف کنید و `setup && restart` |
| `proxychains4` از پوشه‌ی دیگر می‌گوید config not found | `./proxbox-cli shims` (یا `./install.sh --shims-only`) |
| `proxychains4` هنوز همان باینری apt است | `hash -r` بزنید یا شل جدید باز کنید؛ `command -v proxychains4` باید `/usr/local/bin` یا `~/.local/bin` را نشان دهد |
| `ms n/a` در `configs` | mihomo خاموش است یا نود history سلامت ندارد: `./proxbox-cli start` و بعد `./proxbox-cli configs --refresh` |
| `update.sh` از pull امتناع می‌کند | تغییرات محلی را commit کنید یا `./update.sh --stash` بزنید |
| لایه‌ای در `layers` باز نیست | سرویس محلی‌اش را بالا بیاورید (`apt install tor`، dnstt-client/slipstream، xray/v2ray) یا `enabled: false` بگذارید |
| نصب/اجرا بدون اینترنت | `./install.sh --offline` و `./proxbox-cli setup --offline`؛ به `bin/mihomo`، `./venv` و `seeds/providers/` نیاز دارد |
| سرویس systemd مشکل دارد | `journalctl -u proxbox -e` |
| سرورهای مرده در پنل دیده نمی‌شوند | رفتار پیش‌فرض است؛ تیک **Show dead servers** را بزنید یا `/api/servers?include_dead=1` را صدا بزنید |
| یک منبع کشف خطا می‌دهد | ورودی‌های قبلی حفظ می‌شوند؛ با `./proxbox-cli discover --status` یا `--json` خطای منابع را ببینید |

## گام ۹ — حذف کامل (اگر لازم شد)

```bash
./uninstall.sh                # توقف سرویس + حذف کامل پوشه (سوال می‌کند)
./uninstall.sh --yes          # بدون سوال
./uninstall.sh --shims-only   # فقط دستورهای جهانی/سیم‌لینک‌ها حذف شوند
```

حذف‌کننده شیم‌های جهانی، سیم‌لینک‌های `~/proxbox` و `~/proxybox` و بلوک PATH
که خودش اضافه کرده را هم پاک می‌کند.

---

## خلاصه‌ی جعبه‌ابزار

```
./install.sh --no-start | --no-systemd | --no-global | --force-download   ← نصب
./install.sh --update | --refresh | --check-update | --shims-only          ← بروزرسانی
./update.sh [--check|--stash]                                              ← بروزرسانی خودکار
./proxbox-cli  setup|start|stop|restart|status|configs|list|switch|pick|update|upgrade|shims|test|run|sources|doctor|where
./proxbox-cli  prune|discover|protocols|layers|selftest|web
proxychains4 -f runtime/proxychains/<task>.conf <command>   ← استفاده‌ی نهایی (هر پوشه‌ای)
./px  <task|port|index>  <command>      ← proxychains4 (۱۵ task، پورت 1081-1095)
./sx  <task|port|index>  <command>      ← SOCKS5      (پورت 2081-2095)
source ./aliases.sh                     ← px1..pxN / sx1..sxN
```

**یادآوری امنیتی:** نودهای سایتمر پابلیک هستند — برای کار حساس (پسورد، بانک،
لاگین) استفاده نکنید؛ برای آن کارها سرور اختصاصی خودتان را در `static_proxies`
اضافه کنید.
