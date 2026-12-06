پروژه سالم است و کار می‌کند؛ مشکل در شکل فراخوانی است. الان خودم تست کردم:
- سه پورت 1081/1082/1083 روی 127.0.0.1 در حال گوش‌دادن هستند.
- ./proxbox-cli test برای task1 و task2 آی‌پی خروجی متفاوت از آی‌پی مستقیم می‌دهد (یعنی تونل برقرار است).
- ولی proxychains4 curl ... بدون -f خطا می‌دهد: error: no valid proxy found in config — چون /etc/proxychains4.conf سیستم شما [ProxyList] خالی دارد. پس همیشه باید -f با کانفیگ همان task بدهید.
شکل درست دستورات
۱) داخل پوشه پروژه (مسیر نسبی)
cd /mnt/d/Django/proxbox

proxychains4 -f runtime/proxychains/task1-eu.conf curl -s https://api.ipify.org
proxychains4 -f runtime/proxychains/task2-fastest.conf curl -s https://api.ipify.org
۲) از هر جای سیستم (مسیر مطلق — مطمئن‌ترین حالت)
proxychains4 -f /mnt/d/Django/proxbox/runtime/proxychains/task1-eu.conf curl -s https://api.ipify.org
کانفیگ‌ها با مسیر مطلق داخل خودشان ثبت شده‌اند، پس نیازی نیست در پوشه پروژه باشید. فقط مسیر فایل کانفیگ را مطلق بدهید.
۳) میان‌بر خود پروژه (بدون حفظ‌کردن مسیر)
/mnt/d/Django/proxbox/proxbox-cli run task1-eu -- curl -s https://api.ipify.org
/mnt/d/Django/proxbox/proxbox-cli run task2-fastest -- git clone https://github.com/org/repo.git
الگوی کلی
proxychains4 -f <task-config> <command> [args...]
کار	دستور
تست آی‌پی	proxychains4 -f runtime/proxychains/task1-eu.conf curl -s https://api.ipify.org
گیت	proxychains4 -f runtime/proxychains/task2-fastest.conf git clone https://github.com/org/repo.git
pip	proxychains4 -f runtime/proxychains/task1-eu.conf pip install -r requirements.txt
wget	proxychains4 -f runtime/proxychains/task2-fastest.conf wget https://example.com/file.zip
ssh	proxychains4 -f runtime/proxychains/task3-manual.conf ssh user@target.example
دستور سیستمی با sudo	sudo proxychains4 -f /mnt/.../runtime/proxychains/task1-eu.conf apt update
نکات مهم که معمولاً باعث «کار نکردن» می‌شوند
1. -f را فراموش نکنید. بدون آن، کانفیگ پیش‌فرض سیستم (خالی) خوانده می‌شود.
2. مسیر کانفیگ را درست بدهید. اگر در پوشه دیگری هستید، مسیر نسبی runtime/... پیدا نمی‌شود؛ از مسیر مطلق استفاده کنید.
3. proxychains4 اول می‌آید، بعد دستور: proxychains4 -f ... curl ... نه curl ... proxychains4.
4. فقط برنامه‌های داینامیک‌لینک گرفته می‌شوند. باینری‌های استاتیک Go (مثل بعضی ابزارهای تک‌فایلی) از تونل عبور نمی‌کنند.
5. UDP پشتیبانی نمی‌شود؛ DNS روی TCP از داخل تونل حل می‌شود (proxy_dns فعال است).
6. اگر برنامه خودش SOCKS بلد است، مستقیم به پورت وصل کنید (تمیزتر و سریع‌تر):
curl --socks5-hostname 127.0.0.1:1081 https://api.ipify.org
git -c http.proxy=socks5://127.0.0.1:1081 clone https://github.com/org/repo.git
دو نکته درباره وضعیت فعلی
- task3-manual الان FAILED است چون گروه select روی نودی گیر کرده که سالم نیست. با این دستور یک نود سالم انتخاب کنید:
./proxbox-cli list -v
./proxbox-cli switch task3-manual "🇩🇪 Germany"
./proxbox-cli test
- برای استفاده روزمره، می‌توانم برایتان سه alias یا اسکریپت کوتاه (px1, px2, px3) بسازم تا به‌جای مسیر طولانی فقط بنویسید:
px1 curl -s https://api.ipify.org
px2 git clone ...
اگر بخواهید، همین aliasها را در ~/.bashrc اضافه می‌کنم یا اسکریپت px را داخل پروژه می‌سازم.

همه‌چیز داخل پروژه ساخته و روی همین سرویسِ در حال اجرا اعمال شد. خلاصه‌ی کارها و شکل استفاده:
۱) aliasهای داخل پروژه
سه لایه میان‌بر ساختم (هیچ‌چیزی به ~/.bashrc اضافه نشد):
فایل	کار
./px	اجرای هر فرمان از مسیر proxychains4
./sx	اجرای هر فرمان از مسیر SOCKS5
./aliases.sh	source کن تا px1..px15 و sx1..sx15 داشته باشی
bin/aliases/px1..px15	فایل‌های اجرایی آماده (بدون source هم کار می‌کنند)
bin/aliases/sx1..sx15	همان برای SOCKS5
./px -l                                  # جدول ۱۵ task و پورت‌ها
./px 1 curl -s https://api.ipify.org     # proxychains4
./px task4-us git clone https://github.com/org/repo.git
./px 1085 wget https://example.com/f.zip # با شماره پورت
./sx 1 curl -s https://api.ipify.org     # SOCKS5
./sx 13 ...                              # IP چرخشی

source ./aliases.sh
px1  curl -s https://api.ipify.org
sx5  curl -s https://api.ipify.org
pxip 12
۲) SOCKS و Shadowsocks
- هر task حالا دو پورت دارد: mixed (SOCKS5+HTTP) و یک SOCKS5 خالص:
- mixed: 1081 تا 1095
- socks: 2081 تا 2095
- sx از ALL_PROXY / HTTP(S)_PROXY با socks5h:// استفاده می‌کند (برای باینری‌های استاتیک Go هم مناسب است). اگر پورت socks بالا نباشد، خودکار روی mixed fallback می‌کند.
- نودهای Shadowmere خودشان Shadowsocks هستند و mihomo نقش ss-client محلی را دارد. برای سرور اختصاصی خودت، در settings.yaml بخش shadowsocks: را پر کن:
shadowsocks:
  - name: my-ss-server
    server: 1.2.3.4
    port: 8388
    cipher: chacha20-ietf-poly1305
    password: "STRONG-PASSWORD"
- چند منبع اشتراک هم پشتیبانی می‌شود: بخش subscriptions: را از کامنت خارج کن و هر تعداد منبع SS/base64/Clash اضافه کن.
۳) افزایش تعداد و IPها
از ۳ task به ۱۵ task رسید (۳۱۰ نود، فیلترهای کشوری جداگانه):
task1-eu, task2-fastest, task3-manual, task4-us, task5-japan, task6-singapore, task7-uk, task8-germany, task9-netherlands, task10-canada, task11-turkey, task12-asia, task13-rotate (round-robin = IP عوض می‌شود), task14-eu-manual, task15-us-manual.
نتیجه‌ی تست واقعی همین حالا:
task1  → 80.253.251.2
task4  → 15.204.246.108
task5  → 8.209.236.2
task13 → 89.125.151.127 / 51.222.141.125 / ...
برای گروه‌های select که نودشان می‌میرد، دستور جدید:
./proxbox-cli pick                 # همه‌ی گروه‌های select: سریع‌ترین نود زنده
./proxbox-cli pick task15-us-manual
و بعد از هر آپدیت، خودکار هم pick اجرا می‌شود.
۴) آپدیت خودکار منابع
دو مشکل را حل کردم:
1. mihomo در این شبکه برای دانلود از Cloudflare مکرراً TLS handshake timeout می‌داد.
2. آپدیت باید خودکار باشد.
راه‌حل: دانلود با پایتون (که پایدار بود) + کش محلی:
runtime/providers/shadowmere.yaml   ← ۳۱۰ نود کش‌شده
mihomo → type: file (بدون HTTP مستقیم)
و یک کران‌جاب هر ۳۰ دقیقه نصب شد:
./proxbox-cli sources             # منبع، بازه، تعداد نود کش‌شده
./proxbox-cli update              # آپدیت فوری + رفرش provider
./proxbox-cli autoupdate          # وضعیت کران‌جاب
./proxbox-cli autoupdate --install
./proxbox-cli autoupdate --remove
لاگ آپدیت: logs/autoupdate.log — بازه در settings.yaml:
subscription:
  interval_seconds: 1800   # هر ۳۰ دقیقه
۵) نکته‌ی اجرایی
تنظیمات جدید بدون sudo از طریق API روی mihomo فعال شد و پورت‌های ۱۰۸۱–۱۰۹۵ و ۲۰۸۱–۲۰۹۵ همین حالا listening هستند. بعد از هر تغییر آینده در settings.yaml فقط این را بزن:
./proxbox-cli setup && ./proxbox-cli restart
(اگر سرویس systemd است و restart اجازه نخواست، sudo systemctl restart proxbox.)
./proxbox-cli doctor هم الان همه‌ی چک‌ها را سبز نشان می‌دهد.
یادآوری: نودهای رایگان ناپایدارند؛ برای کار حساس از shadowsocks: یا static_proxies: با سرور اختصاصی خودت استفاده کن.