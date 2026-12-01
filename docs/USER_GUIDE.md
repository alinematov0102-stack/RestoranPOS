# Restoran3D — foydalanish qo'llanmasi / руководство / user guide

Ushbu qo'llanma tizimning barcha bo'limlarini uch tilda tushuntiradi. Ilova ichida ham
**Qo'llanma** sahifasi (`/help`) mavjud — u tanlangan tilga mos ko'rsatmalarni ko'rsatadi.

---

## 🇺🇿 O'zbekcha

### 1. Kirish va rollar
- Tizimga login va parol bilan kirasiz. Rollar: **admin**, **menejer**, **kassir**, **ofitsiant**, **oshxona**.
- Har bir rol faqat o'ziga ruxsat berilgan bo'limlarni ko'radi (masalan, ofitsiant POS va stollarni, oshxona esa oshxona ekranini).
- Admin **Sozlamalar → Profil** bo'limida ism, telefon va tilni o'zgartiradi, parolni yangilaydi.

### 2. POS kassa va buyurtmalar
1. **POS kassa** bo'limida kategoriyani tanlab, mahsulotni bosing — u savatga tushadi.
2. Miqdorni `− 1 +` bilan o'zgartirasiz, izoh qo'shishingiz mumkin.
3. Buyurtma turi: **zalda**, **olib ketish**, **yetkazib berish**. Zalda bo'lsa stol tanlanadi.
4. **To'lov**: naqd yoki karta, kerak bo'lsa mijozga chegirma va bonus qo'llanadi.
5. To'lovdan keyin chek avtomatik chop etiladi; chekni keyin ham qayta chiqarish mumkin.
6. Buyurtma bekor qilinsa sabab yoziladi va u oshxonaga yuborilmaydi.

### 3. Menyu, kategoriya va mahsulotlar
- **Kategoriyalar** va **Mahsulotlar** bo'limida nom (uz/ru/en), narx, rasm, tarkib va mavjudligini boshqarasiz.
- Rasm yuklashda PNG/JPEG/WebP, 5 MB gacha. Rasm va narx o'zgarishi mijoz menyusida darhol ko'rinadi.
- Mahsulotni vaqtincha sotuvdan chiqarish uchun «mavjud emas» tugmasidan foydalanasiz.

### 4. Stollar, QR va public menyu
- **Stollar** bo'limida stol qo'shasiz; har bir stol uchun QR kod yaratiladi.
- Mijoz QR ni skanerlab `/menu` sahifasida uch tilda menyuni ko'radi va o'zi buyurtma beradi.
- Bronlar **Bronlar** bo'limida tasdiqlanadi, stolga o'tqaziladi yoki yakunlanadi.

### 5. Mijozlar (CRM)
- **Mijozlar** bo'limida ism, telefon, tug'ilgan kun, bonus ballari va buyurtmalar tarixi saqlanadi.
- Har bir buyurtma mijozga bog'lanadi; bonuslar to'lovda ishlatiladi.

### 6. Ombor va moliya
- **Ombor**: ingredientlar, minimal qoldiq, kirim/chiqim harakatlari. Qoldiq kamayganda ogohlantirish keladi.
- **Moliya**: kirim/chiqim, kunlik yopilish, kassa qoldig'i. Maosh to'lovlari xarajat sifatida yoziladi.

### 7. HR: davomat, smena, oylik
- **HR** bo'limida sanani tanlab, har bir xodim uchun holatni belgilang: **keldi**, **kechikdi**, **yo'q**, **ta'til**; kirish/chiqish vaqtini yozing va **Davomatni saqlash** ni bosing.
- **Smenalar** jadvali: xodim, sana, boshlanish va tugash vaqti.
- **Oylik hisobi**: davr uchun hisoblangan, to'langan va qoldiq summalar. To'lov **Hisobotlar → Ishchilar oyligi** bo'limida amalga oshiriladi.

### 8. Hisobotlar va zaxira
- **Hisobotlar**: savdo, foyda, eng ko'p sotilgan taomlar, davr bo'yicha eksport (Excel/PDF).
- **Audit** jurnali barcha muhim amallarni yozadi.
- **Zaxira**: «Yangi zaxira» bazani JSON faylga saqlaydi. Tiklash serverda `python manage.py restore_backup <fayl>`.
- Avtomatik zaxira: `python manage.py auto_backup` ni cron/kampanchiya orqali har kuni ishga tushiring.

### 9. Tarif, obuna va litsenziya
- Tariflar: **Basic** (5 xodim, 60 mahsulot, 10 stol), **Standard** (20/300/40, moliya, ombor, HR), **Premium** (barcha modullar, audit, zaxira, multi-tenant).
- **Sozlamalar → Obuna va litsenziya**: joriy tarif, amal qilish muddati, qolgan kunlar va litsenziya kaliti ko'rinadi.
- Kalitni faollashtirish uchun maydonga kalitni kiritib **Faollashtirish** ni bosing.
- Muddat tugasa tizim faqat o'qish rejimida ishlaydi (yangi yozuvlar 402 xatosi bilan bloklanadi) — obunani yangilang.

### 10. Multi-tenant (ko'p restoran)
- Har bir restoran alohida **tenant**: o'z menyusi, xodimlari, buyurtmalari, hisobotlari va sozlamalari. Boshqa restoran ma'lumotlari ko'rinmaydi.
- Platforma administratori **Restoranlar** bo'limida yangi restoran qo'shadi (nom, slug, telefon, admin login/parol), tarifni yangilaydi, litsenziya kalitini almashtiradi yoki restoranni vaqtincha to'xtatadi.
- Yangi restoran menyusi: `https://<domen>/menu?slug=<slug>`.

---

## 🇷🇺 Русский

### 1. Вход и роли
- Вход по логину и паролю. Роли: **админ**, **менеджер**, **кассир**, **официант**, **кухня**. Каждая роль видит только свои разделы.
- Профиль, телефон, язык и пароль меняются в **Настройки → Профиль**.

### 2. POS и заказы
1. В **POS** выберите категорию и нажмите на блюдо — оно попадёт в корзину.
2. Количество меняется кнопками `− 1 +`, можно добавить комментарий.
3. Тип заказа: **в зале**, **на вынос**, **доставка** (для зала выбирается стол).
4. Оплата наличными или картой, скидки и бонусы клиента.
5. Чек печатается автоматически и может быть напечатан повторно.
6. При отмене указывается причина, заказ не уходит на кухню.

### 3. Меню и товары
- В разделах **Категории** и **Товары** задаются названия (uz/ru/en), цена, фото, состав и доступность.
- Фото: PNG/JPEG/WebP до 5 МБ. Изменения сразу видны в публичном меню.

### 4. Столы, QR и публичное меню
- В **Столы** создаются столы и QR-коды. Гость сканирует QR и заказывает сам на `/menu` на трёх языках.
- Брони подтверждаются в разделе **Брони**.

### 5. CRM
- **Клиенты**: имя, телефон, день рождения, бонусы и история заказов. Бонусы применяются при оплате.

### 6. Склад и финансы
- **Склад**: ингредиенты, минимальный остаток, приход/расход, уведомления о низком остатке.
- **Финансы**: доходы/расходы, закрытие дня, остаток кассы. Зарплаты проводятся как расход.

### 7. HR: явка, смены, зарплата
- В **HR** выберите дату и отметьте статус каждого сотрудника: **пришёл**, **опоздал**, **отсутствует**, **отпуск**; укажите время прихода/ухода и нажмите **Сохранить явку**.
- **Смены**: сотрудник, дата, начало и конец.
- **Расчёт зарплаты**: начислено, выплачено, остаток за период. Выплата — в **Отчёты → Зарплата сотрудников**.

### 8. Отчёты и резервные копии
- **Отчёты**: продажи, прибыль, топ блюд, экспорт в Excel/PDF за период.
- **Аудит** фиксирует важные действия.
- **Резерв**: «Новая копия» сохраняет базу в JSON; восстановление — `python manage.py restore_backup <файл>`; автокопия — `python manage.py auto_backup` по cron.

### 9. Тариф, подписка и лицензия
- **Basic** (5 сотрудников, 60 товаров, 10 столов), **Standard** (20/300/40, финансы, склад, HR), **Premium** (все модули, аудит, резерв, multi-tenant).
- В **Настройки → Подписка и лицензия** видны тариф, срок, остаток дней и ключ. Введите ключ и нажмите **Активировать**.
- После окончания срока доступно только чтение (запись возвращает 402) — продлите подписку.

### 10. Multi-tenant
- Каждый ресторан — отдельный тенант со своими меню, сотрудниками, заказами, отчётами и настройками.
- Администратор платформы в разделе **Рестораны** добавляет ресторан (название, slug, телефон, логин/пароль админа), продлевает тариф, меняет лицензионный ключ и приостанавливает доступ.
- Меню ресторана: `https://<домен>/menu?slug=<slug>`.

---

## 🇬🇧 English

### 1. Sign-in and roles
- Sign in with username and password. Roles: **admin**, **manager**, **cashier**, **waiter**, **kitchen**. Each role sees only its sections.
- Update name, phone, language and password in **Settings → Profile**.

### 2. POS and orders
1. In **POS** pick a category and tap a product to add it to the cart.
2. Change quantity with `− 1 +`, add a note if needed.
3. Order type: **dine-in**, **takeaway**, **delivery** (dine-in needs a table).
4. Take cash or card payment; discounts and customer bonuses apply.
5. The receipt prints automatically and can be reprinted.
6. Cancelling requires a reason; cancelled orders never reach the kitchen.

### 3. Menu and products
- Manage names (uz/ru/en), price, photo, ingredients and availability in **Categories** and **Products**.
- Photos: PNG/JPEG/WebP up to 5 MB. Changes appear in the public menu immediately.

### 4. Tables, QR and public menu
- Create tables in **Tables**; each gets a QR code. Guests scan it and order themselves at `/menu` in three languages.
- Confirm, seat or complete reservations in **Reservations**.

### 5. CRM
- **Customers** stores name, phone, birthday, bonus points and order history; bonuses are redeemed at payment.

### 6. Inventory and finance
- **Inventory**: ingredients, minimum stock, stock movements, low-stock alerts.
- **Finance**: income/expenses, daily close, cash balance. Salary payouts are booked as expenses.

### 7. HR: attendance, shifts, payroll
- In **HR** pick a date and mark each employee **present**, **late**, **absent** or **leave**, enter check-in/out and press **Save attendance**.
- **Shifts**: employee, date, start and end time.
- **Payroll**: expected, paid and remaining amounts for the period. Pay from **Reports → Staff salaries**.

### 8. Reports and backups
- **Reports**: sales, profit, top products, Excel/PDF export for a period.
- **Audit** logs important actions.
- **Backup**: “New backup” writes the database to JSON; restore with `python manage.py restore_backup <file>`; schedule `python manage.py auto_backup` with cron.

### 9. Plans, subscription and licence
- **Basic** (5 staff, 60 products, 10 tables), **Standard** (20/300/40 plus finance, inventory, HR), **Premium** (all modules, audit, backups, multi-tenant).
- **Settings → Subscription and licence** shows the plan, period, days left and licence key. Paste a key and press **Activate**.
- When the period ends the system becomes read-only (writes return 402) until you renew.

### 10. Multi-tenant
- Every restaurant is a separate tenant with its own menu, staff, orders, reports and settings.
- The platform owner adds restaurants in **Restaurants** (name, slug, phone, admin login/password), renews plans, rotates licence keys and suspends access.
- Restaurant menu URL: `https://<domain>/menu?slug=<slug>`.
