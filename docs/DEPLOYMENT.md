# O'rnatish va serverga joylashtirish yo'riqnomasi

## 1. Talablar
- Python 3.11+ (backend), Node.js 20+ (frontend)
- PostgreSQL 15+ (tavsiya) yoki SQLite (kichik o'rnatish uchun)
- Redis 7+ — WebSocket/realtime va cache uchun (ixtiyoriy, lekin tavsiya etiladi)
- Nginx (yoki Caddy) — statik fayllar va reverse proxy
- Windows/Linux/macOS

## 2. Lokal o'rnatish

```bash
git clone <repo> restoran3d && cd restoran3d
```

### Backend
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate | Linux/macOS: source .venv/bin/activate
pip install -r backend/requirements.txt
cp backend/.env.example backend/.env        # qiymatlarni to'ldiring
cd backend
python manage.py migrate
python manage.py seed_demo                  # ixtiyoriy demo ma'lumot
python manage.py createsuperuser            # platforma administratori
python manage.py runserver 127.0.0.1:8000
```

### Frontend
```bash
cd frontend
npm install
echo "VITE_API_URL=http://127.0.0.1:8000/api" > .env.local
npm run dev
```

Brauzerda `http://127.0.0.1:5173` ochiladi, API `http://127.0.0.1:8000/api`.

## 3. Muhim environment o'zgaruvchilari (`backend/.env`)

| Nomi | Tavsif |
| --- | --- |
| `DJANGO_SECRET_KEY` | Uzun tasodifiy kalit (majburiy) |
| `DJANGO_DEBUG` | Productionda `0` |
| `DJANGO_ALLOWED_HOSTS` | `api.example.com,localhost` |
| `DATABASE_URL` | `postgres://user:pass@host:5432/db` (bo'lmasa SQLite) |
| `REDIS_URL` | `redis://127.0.0.1:6379/0` (channels/cache) |
| `CORS_ALLOWED_ORIGINS` | `https://pos.example.com` |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | `https://api.example.com` |
| `TELEGRAM_BOT_TOKEN` | Ixtiyoriy: buyurtma bildirishnomalari |

Frontend (`frontend/.env.production`):
```
VITE_API_URL=https://api.example.com/api
VITE_WS_URL=wss://api.example.com/ws
```

## 4. Ma'lumotlar bazasi va migratsiyalar
```bash
cd backend
python manage.py migrate
python manage.py seed_plans          # Basic/Standard/Premium tariflarini yaratadi (idempotent)
python manage.py collectstatic --noinput
```
Har bir yangi versiyada `migrate` ni qayta ishga tushiring. `0009_tenant_bootstrap`
mavjud o'rnatishni bitta restoranga bog'laydi va bir yillik litsenziya yaratadi —
yangi bazada bu avtomatik bo'sh restoran yaratadi.

## 5. Production serverga joylashtirish (Linux + Nginx + systemd)

### 5.1 Kodni joylash
```bash
sudo mkdir -p /srv/restoran3d && sudo chown $USER /srv/restoran3d
git clone <repo> /srv/restoran3d && cd /srv/restoran3d
python3 -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements.txt
cd frontend && npm ci && npm run build && cd ..
```

### 5.2 Backend (gunicorn + uvicorn worker)
```bash
cd /srv/restoran3d/backend
python manage.py migrate
python manage.py collectstatic --noinput
gunicorn config.asgi:application -k uvicorn.workers.UvicornWorker -w 3 -b 127.0.0.1:8000
```

`/etc/systemd/system/restoran3d.service`:
```ini
[Unit]
Description=Restoran3D API
After=network.target postgresql.service redis.service

[Service]
User=www-data
WorkingDirectory=/srv/restoran3d/backend
EnvironmentFile=/srv/restoran3d/backend/.env
ExecStart=/srv/restoran3d/.venv/bin/gunicorn config.asgi:application -k uvicorn.workers.UvicornWorker -w 3 -b 127.0.0.1:8000
Restart=always

[Install]
WantedBy=multi-user.target
```
```bash
sudo systemctl daemon-reload && sudo systemctl enable --now restoran3d
```

### 5.3 Nginx
```nginx
server {
    listen 80;
    server_name api.example.com;
    client_max_body_size 20M;

    location /static/ { alias /srv/restoran3d/backend/staticfiles/; }
    location /media/  { alias /srv/restoran3d/backend/media/; }
    location /ws/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
    }
    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}

server {
    listen 80;
    server_name pos.example.com;
    root /srv/restoran3d/frontend/dist;
    index index.html;
    location / { try_files $uri $uri/ /index.html; }
}
```
`sudo certbot --nginx -d api.example.com -d pos.example.com` bilan HTTPS yoqing.

## 6. Railway / Render (bulut)
1. Repozitoriyni ulang; backend uchun root katalog `backend`, start buyrug'i:
   `python manage.py migrate && gunicorn config.asgi:application -k uvicorn.workers.UvicornWorker -b 0.0.0.0:$PORT`
2. PostgreSQL va Redis plaginlarini qo'shing — `DATABASE_URL` va `REDIS_URL` avtomatik beriladi.
3. `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=0`, `DJANGO_ALLOWED_HOSTS=<railway-domen>`, `CORS_ALLOWED_ORIGINS=<frontend-domen>` ni o'rnating.
4. Frontendni Vercel/Netlify ga `frontend` katalogidan joylang, `VITE_API_URL=https://<api-domen>/api`.
5. Deploydan keyin `createsuperuser` ni bir marta bajaring (Railway: `railway run python manage.py createsuperuser`).

## 7. Zaxira va tiklash
```bash
cd backend
python manage.py auto_backup                 # zaxira yaratadi
python manage.py restore_backup backups/<fayl>.json
```
Cron (har kuni 03:00):
```
0 3 * * * cd /srv/restoran3d/backend && /srv/restoran3d/.venv/bin/python manage.py auto_backup >> /var/log/restoran3d-backup.log 2>&1
```
Tavsiya: `pg_dump` bilan kunlik baza nusxasi + zaxira fayllarini boshqa server/S3 ga ko'chirish.

## 8. Yangilanish (deploy) tartibi
```bash
cd /srv/restoran3d && git pull
source .venv/bin/activate && pip install -r backend/requirements.txt
cd backend && python manage.py migrate && python manage.py collectstatic --noinput
sudo systemctl restart restoran3d
cd ../frontend && npm ci && npm run build
```
Frontend statik bo'lgani uchun Nginx yangi `dist` ni darhol beradi; brauzer keshini yangilash uchun sahifani yangilang.

## 9. Tekshirish ro'yxati
- [ ] `GET https://api.example.com/api/health/` — 200
- [ ] Login → `/api/auth/me/` `modules` va `subscription` qaytaradi
- [ ] POS da buyurtma → to'lov → chek
- [ ] Public menyu `https://pos.example.com/menu?slug=<slug>`
- [ ] HR davomat → oylik hisobi yangilanadi
- [ ] Sozlamalar → Obuna: tarif, muddat, litsenziya kaliti ko'rinadi
- [ ] Zaxira yaratish va `restore_backup` sinovi
- [ ] HTTPS va WebSocket (`/ws/notifications/`) ulanishi

## 10. Muammolarni bartaraf etish
| Belgi | Sabab / yechim |
| --- | --- |
| 401 barcha so'rovlarda | Token muddati tugagan — qayta kiring; `SIMPLE_JWT` sozlamalarini tekshiring |
| 402 `subscription_inactive` | Obuna muddati tugagan — Sozlamalar → Obuna da yangilang |
| 403 «Bu amal uchun ruxsatingiz yo'q» | Rol moduli yopiq yoki boshqa tenant ma'lumoti |
| Menyu bo'sh | `slug` noto'g'ri yoki restoran `is_active=0` |
| WebSocket ulanmaydi | Nginx `Upgrade` sarlavhalari va `REDIS_URL` |
| Rasm yuklanmaydi | `MEDIA_ROOT` huquqlari yoki 5 MB limit |
