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
6. mihomo اجرا شد، subscription سایتمر دانلود شد و تست اولیه گرفته شد.

اگر هنوز نصب نکرده‌اید: `./install.sh` (یا `sudo ./install.sh`).

## گام ۱ — ببینید همه‌چیز سالم است

```bash
./proxbox-cli status
./proxbox-cli doctor
./proxbox-cli test
```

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

> نکته: `-f` یعنی «از این کانفیگ استفاده کن»؛ فایل `/etc/proxychains4.conf`
> سیستم شما هیچ‌وقت تغییر نمی‌کند.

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
source ./aliases.sh                       # px1..px15 و sx1..sx15 در همین شل
px4 curl -s https://api.ipify.org         # task4-us
```

اگر برنامه‌ای خودش SOCKS بلد است، مستقیم به پورت وصلش کنید:

```bash
curl --socks5-hostname 127.0.0.1:1081 https://api.ipify.org
git -c http.proxy=socks5://127.0.0.1:1081 clone ...
```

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
| آپدیت فوری subscription | `./proxbox-cli update` |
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
| سرویس systemd مشکل دارد | `journalctl -u proxbox -e` |

## گام ۹ — حذف کامل (اگر لازم شد)

```bash
./uninstall.sh          # توقف سرویس + حذف کامل پوشه (سوال می‌کند)
```

---

## خلاصه‌ی جعبه‌ابزار

```
./install.sh --no-start | --no-systemd | --force-download   ← نصب
./proxbox-cli  setup|start|stop|restart|status|list|switch|pick|update|sources|test|run|list-sources|doctor|where
./px  <task|port|index>  <command>      ← proxychains4 (۱۵ task، پورت 1081-1095)
./sx  <task|port|index>  <command>      ← SOCKS5      (پورت 2081-2095)
source ./aliases.sh                     ← px1..px15 / sx1..sx15
```

**یادآوری امنیتی:** نودهای سایتمر پابلیک هستند — برای کار حساس (پسورد، بانک،
لاگین) استفاده نکنید؛ برای آن کارها سرور اختصاصی خودتان را در `static_proxies`
اضافه کنید.
