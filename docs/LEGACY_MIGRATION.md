# Eski tizimdan ko'chirish

## Nima saqlangan

Eski PHP/Laravel kodi repodan olib tashlangan. Faqat ma'lumot ko'chirish uchun kerakli narsalar qoldi:

- `backend/core/management/commands/import_legacy.py` — eski MySQL bazasini o'qiydi.
- `docs/legacy_schema.sql` — eski `foodadmin` bazasi sxemasi (ma'lumot uchun).
- Eski 3D modellar (`uploads/models/*.glb`) va rasmlar: `--images` bilan ko'rsatilgan papkadan olinadi.

Eski kodning to'liq nusxasi kerak bo'lsa, git tarixidagi oldingi commit yoki `restoran3d_v8.zip` arxividan foydalaning.

## Ma'lumotlarni ko'chirish

`import_legacy` eski MySQL bazasini (`foodadmin`) o'qiydi: admin, categories, products, restaurant_tables, orders, order_items, transactions.

```bash
cd backend
../.venv/Scripts/python.exe manage.py import_legacy \
  --host 127.0.0.1 --port 3306 \
  --user root --password "***" \
  --database foodadmin \
  --images "D:/OpenServer/domains/restoran3d/uploads" \
  --confirm
```

Xususiyatlari:

- `--confirm` bo'lmasa faqat dry-run.
- Buyurtmalar `uuid5` asosidagi barqaror `client_uuid` bilan yoziladi — buyruqni qayta ishga tushirish dublikat yaratmaydi.
- Eski statuslar (`yangi`, `qabul qilingan`, `tayyorlanmoqda`, `tayyor`, `yetkazilmoqda`, `yakunlangan`, `bekor qilindi`) yangi statuslarga map qilinadi.
- Rasmlar `--images` papkasidan `MEDIA_ROOT/products/` ga nusxalanadi.
- Eski parol hash'lari ko'chirilmaydi (PHP `password_hash` Django'ga mos emas). Import qilingan xodimlarga yangi parol bering:

```bash
../.venv/Scripts/python.exe manage.py changepassword admin
```

## Tekshirish

```bash
cd backend
../.venv/Scripts/python.exe manage.py shell -c "
from core.models import Order, Product, User
print('orders', Order.objects.count())
print('products', Product.objects.count())
print('users', User.objects.count())
print(list(Order.objects.values_list('number','status')[:5]))
"
```

Import oldidan va keyin `auto_backup` qiling:

```bash
../.venv/Scripts/python.exe manage.py auto_backup --keep 30
```

## Parallel ishlash davri

1. Yangi tizimni ichki tarmoqda sinang (POS, oshxona, hisobot).
2. Xodimlarni o'qiting; eski tizim hali ochiq tursin.
3. Bir kunda bir marta `import_legacy` ni qayta ishga tushiring — yangi buyurtmalar qo'shiladi.
4. Ishonch hosil bo'lgach, eski PHP saytni o'chirib qo'ying (fayllarni o'chirmasdan, faqat DNS/nginx'dan olib tashlang).
5. Yakuniy backup va arxiv yarating.

## Ma'lum cheklovlar

- **Mijoz buyurtmasini bekor qilish** — `/my-orders` sahifasida public UUID orqali ishlaydi; sabab majburiy, to‘langan buyurtma faqat restoran tomonidan refund qilinadi.
- **Avtomatik tarjima** — eski `auto_translate.php` kabi Google gtx endpointidan foydalanadi. `translate_catalog` buyrug‘i bo‘sh RU/EN maydonlarini to‘ldiradi; endpoint 429 qaytarsa, saqlash bloklanmaydi va keyin qayta urinish mumkin.
- **Kunlik yopilish** — `daily_close` o‘tgan kunlar uchun `DailyClosure` snapshot yaratadi. Yangi to‘lovlar alohida kirim bo‘lgani uchun faqat transaksiyasi yo‘q (import qilingan) buyurtmalar qo‘shiladi; qayta ishga tushirish dublikat yaratmaydi.

- Bu kompyuterda MySQL va OpenServer bazasi ishlamayotgani uchun import real ma'lumotda sinalmagan.
- Eski `model3d`, `hero` kabi vizual helperlar yangi admin panelga ko'chirilmagan; ular faqat eski saytda qoladi.
- Eski buyurtma raqamlari `L000123` ko'rinishida saqlanadi, yangi buyurtmalar `YYMMDD-NNNN` formatida.
