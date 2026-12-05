# Restoran3D

Restoran boshqaruvi uchun zamonaviy platforma: **Django 6 + DRF + Channels**, **Vue 3 + Vite**, **PostgreSQL + Redis**, **Flutter** va **Docker + Nginx**.

Eski PHP/Laravel kod bazasi olib tashlangan. Eski MySQL ma'lumotlarini ko'chirish uchun `import_legacy` buyrug'i va `docs/legacy_schema.sql` saqlangan ([qo'llanma](docs/LEGACY_MIGRATION.md)).

## Tarkib

```
backend/            Django API, WebSocket, admin, testlar
frontend/           Vue 3 admin panel + POS (Vite, Pinia, Vue I18n)
mobile/             Flutter ilova (Android/iOS)
deploy/             Docker uchun env namunasi
scripts/            Jonli smoke-test (Node)
docs/               Arxitektura, deploy, Vercel+Render, eski bazadan ko'chirish
docker-compose.yml  PostgreSQL + Redis + Daphne + Nginx (bitta serverga)
render.yaml         Render Blueprint (backend uchun)
frontend/vercel.json  Vercel sozlamasi (frontend uchun)
```

## Asosiy imkoniyatlar

- **3D menyu** — mahsulotga `.glb` model yuklanadi (admin → Mahsulotlar), mijoz `/menu` da kartochkani bosib 3D aylantiradi, AR (telefonda stol ustida ko'rish) ishlaydi. Fayl serverda `glTF 2.0` sarlavhasi va 30 MB limit bo'yicha tekshiriladi; viewer faqat kerak bo'lganda yuklanadi. Dizayn: qaymoq + espresso + sharob rangi + oltin palitra, serif sarlavhalar, kartochka egilishi va paydo bo'lish animatsiyalari.
- **Dashboard** — kunlik tushum, buyurtmalar, 7 kunlik savdo, stollar, kam qolgan zaxiralar, so'nggi buyurtmalar.
- **POS** — kategoriya/qidiruv, savat, miqdor, izoh, stol, mijoz, zal/olib ketish/yetkazish, naqd/karta, chek, to'lov tarixi, bekor qilish. Har bir amal API orqali, sahifa reload'siz.
- **Buyurtmalar** — filtrlar, status oqimi (`new → accepted → preparing → ready → completed/cancelled`), to'lov va qaytarish, 80 mm chek.
- **Oshxona (KDS)** — real-time navbat, kutish vaqti, status tugmalari.
- **Katalog** — mahsulot/kategoriya 3 tilda, retsept va ingredientlar, mavjudlik; bo‘sh RU/EN maydonlarini Google gtx orqali to‘ldiruvchi **avtomatik tarjima** tugmasi.
- **Stollar** — holat, QR token, QR menyu havolasi.
- **Mijozlar, ombor, moliya, hisobotlar (XLSX va PDF), audit, zaxira, sozlamalar.**
- **Real-time** — Django Channels + WebSocket; uzilishda avtomatik qayta ulanish va bildirishnoma; buyurtma `client_uuid` bilan idempotent.
- **WebSocket autentifikatsiyasi** — JWT URL’ga qo‘yilmaydi: `POST /api/auth/ws-ticket/` 30 soniyalik bir martalik ticket beradi, ulanish `?ticket=…` bilan ochiladi. `?token=` qo‘llab-quvvatlanmaydi.
- **UZ / RU / EN** — Vue I18n, mahsulot va kategoriya tarjimalari, serverdagi chek matnlari.
- **Dark / Light** — barcha sahifalarda, `localStorage`da saqlanadi.
- **Rollar** — ADMIN, MENEJER, KASSIR, AFITSANT, OSHXONA; ruxsatlar serverda tekshiriladi (`core/permissions.py`), URL bilan chetlab o'tib bo'lmaydi.
- **Mijozlar sayti** — `/menu` va `/menu/:token` QR menyu, stolsiz olib ketish/yetkazish, `/my-orders` buyurtmalar tarixi va sabab bilan **bekor qilish**, `/reserve` stol bron qilish; bronlar admin panelning **Bronlar** bo‘limida tasdiqlanadi.
- **Kunlik yopilish** — o‘tgan kunlar savdosi `DailyClosure` snapshot sifatida yopiladi; qayta ishga tushirish dublikat yaratmaydi. Yangi to‘lovlar allaqachon `Transaction` bo‘lib yozilgan, shuning uchun faqat hali kirimga yozilmagan (masalan, import qilingan) buyurtmalar qo‘shiladi — ikki marta hisoblash bo‘lmaydi.

## Lokal ishga tushirish (Windows, SQLite)

Talab: Python 3.12+ va Node.js 20+.

```bash
# 1. Virtual muhit
py -m venv .venv
.venv/Scripts/python.exe -m pip install -r backend/requirements.txt

# 2. Baza va demo ma'lumot
cd backend
../.venv/Scripts/python.exe manage.py migrate
../.venv/Scripts/python.exe manage.py seed_demo --password "Admin12345!"
../.venv/Scripts/python.exe manage.py runserver 127.0.0.1:8000

# 3. Boshqa terminalda frontend
cd frontend
npm install
npm run dev -- --port 5173
```

Ochish: <http://127.0.0.1:5173> · API health: <http://127.0.0.1:8000/api/health/>

Demo hisoblar (parol `Admin12345!`):

| Login | Rol |
|---|---|
| admin | Administrator |
| manager | Menejer |
| cashier | Kassir |
| waiter | Afitsant |
| kitchen | Oshxona |

> `seed_demo` — bu **demo** ma'lumot. Haqiqiy restoran ma'lumotlari uchun ishlatmang; productionda parolni almashtiring.

## Testlar va tekshiruvlar

```bash
cd backend
../.venv/Scripts/python.exe manage.py test core.tests          # to'liq to'plam
../.venv/Scripts/python.exe manage.py check

# Katalog tarjimalari va kunlik yopilish (ixtiyoriy, cron/manager buyrug'i)
../.venv/Scripts/python.exe manage.py translate_catalog --dry-run
../.venv/Scripts/python.exe manage.py translate_catalog
../.venv/Scripts/python.exe manage.py daily_close

# Jonli API + WebSocket smoke-test (server ishlab turishi kerak)
node scripts/smoke-test.mjs http://127.0.0.1:8000             # 13 tekshiruv

cd frontend && npm run build                                   # production build
```

`scripts/smoke-test.mjs` login, POS buyurtma, `order.created`/`order.paid` WebSocket hodisalari, idempotent qayta yuborish, to'lov, chek, oshxona navbati va dashboard ko'rsatkichlarini tekshiradi.

## Muhit o'zgaruvchilari

| Nom | Maqsad |
|---|---|
| `DJANGO_SECRET_KEY` | Productionda majburiy |
| `DJANGO_DEBUG` | `0` production uchun |
| `DJANGO_ALLOWED_HOSTS` | Domenlar, vergul bilan |
| `DJANGO_CSRF_TRUSTED_ORIGINS`, `CORS_ALLOWED_ORIGINS` | Frontend origini |
| `POSTGRES_DB/USER/PASSWORD/HOST/PORT` | Bo'lsa PostgreSQL, aks holda SQLite |
| `DATABASE_URL` | `postgres://...` (POSTGRES_* o'rniga) |
| `REDIS_URL` | Cache + Channels layer |
| `ADMIN_USERNAME` / `ADMIN_PASSWORD` | Birinchi admin (start paytida yaratiladi) |
| `SERVE_MEDIA` | `1` bo'lsa Django `/media/` ni o'zi beradi (Nginx yo'q bo'lganda) |
| `S3_BUCKET`, `S3_ENDPOINT_URL`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`, `S3_PUBLIC_DOMAIN` | Rasm va `.glb` uchun S3-mos xotira |
| `COOKIE_SECURE` | HTTPS ostida `1` |
| `VITE_API_URL` | Frontend API manzili (default `/api`) |
| `VITE_WS_URL` | WebSocket manzili (ixtiyoriy) |

## Vercel + Render

Frontend Vercel'da, backend Render'da ishlaydi (Django + WebSocket Vercel'da ishlamaydi). Batafsil: [docs/VERCEL_RENDER.md](docs/VERCEL_RENDER.md).

```bash
# Production'da birinchi admin (demo ma'lumotsiz), env orqali:
ADMIN_USERNAME=owner ADMIN_PASSWORD='uzun-parol' python manage.py create_admin
```

## Docker + Nginx

```bash
cp deploy/.env.example deploy/.env    # parollar va domenni tahrirlang
docker compose --env-file deploy/.env up -d --build
```

Sayt: <http://localhost:8080> · Nginx `/api`, `/ws`, `/media`, `/static` va SPA marshrutlarini boshqaradi. Batafsil: [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Flutter

```bash
cd mobile
flutter pub get
flutter analyze
flutter run --dart-define=API_URL=http://10.0.2.2:8000/api
```

Android emulyatori uchun default `10.0.2.2`; iOS simulyatorida `http://127.0.0.1:8000/api`; real qurilmada LAN IP. Batafsil: [mobile/README.md](mobile/README.md).

## Hujjatlar

- [Arxitektura](docs/ARCHITECTURE.md)
- [Deploy qo'llanmasi](docs/DEPLOYMENT.md)
- [Eski bazadan ko'chirish](docs/LEGACY_MIGRATION.md)

## Ma'lum cheklovlar

- Flutter SDK bu muhitda o'rnatilmagan: ilova `flutter analyze`/`flutter build` bilan tekshirilmagan va APK qurilmagan. Kod backend API sxemasiga mos yozilgan (batafsil: `mobile/README.md`).
- Docker Desktop/WSL2 o'rnatilmagan (WSL feature Disabled; yoqish administrator ruxsatini talab qiladi). Shu sababli Docker Compose stack hali ishga tushirilmagan; `docker-compose.yml` sintaksisi tekshirilgan. Backend SQLite + in-memory layer bilan, frontend Vite bilan real tekshirilgan.
- Vercel faqat frontend uchun; backend alohida hostingda bo'lishi shart.
- Render'ga deploy `render.yaml` bo'yicha yozilgan, lekin bu muhitda real akkauntda sinab ko'rilmagan.
- Eski PHP bazasini import qilish (`import_legacy`) real MySQL bazasisiz sinalmagan.
- Productionda Nginx orqasida HTTPS (Caddy/Traefik yoki sertifikat) qo'shish tavsiya etiladi.
# RestoranPOS
