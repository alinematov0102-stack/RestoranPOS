# Deploy qo'llanmasi

## 1. Talablar

- Docker Engine 24+ va Docker Compose v2
- Domen (HTTPS uchun) yoki ichki tarmoq IP
- 2 GB RAM (PostgreSQL + Redis + Daphne + Nginx uchun qulay)

## 2. Konfiguratsiya

```bash
cp deploy/.env.example deploy/.env
```

`deploy/.env` ichida majburiy:

```env
POSTGRES_PASSWORD=<uzun-tasodifiy-parol>
DJANGO_SECRET_KEY=<50+ belgili-tasodifiy-kalit>
DJANGO_ALLOWED_HOSTS=restoran.example.com,localhost,127.0.0.1
DJANGO_CSRF_TRUSTED_ORIGINS=https://restoran.example.com
CORS_ALLOWED_ORIGINS=https://restoran.example.com
COOKIE_SECURE=1
HTTP_PORT=8080
```

`DJANGO_SECRET_KEY` yaratish:

```bash
python -c "import secrets; print(secrets.token_urlsafe(64))"
```

## 3. Ishga tushirish

```bash
docker compose --env-file deploy/.env up -d --build
```

Nima bo'ladi:

1. PostgreSQL va Redis healthcheck'dan o'tadi.
2. Backend image quriladi; `entrypoint.sh` migratsiya va `collectstatic` bajaradi.
3. Daphne `0.0.0.0:8000` da ASGI (HTTP + WebSocket) xizmatini beradi.
4. Nginx SPA'ni va reverse proxy'ni ko'taradi.

Tekshirish:

```bash
docker compose --env-file deploy/.env ps
curl -fsS http://localhost:8080/api/health/
docker compose --env-file deploy/.env logs -f backend
```

## 4. Birinchi ma'lumot

Demo ma'lumot bilan sinash:

```bash
docker compose --env-file deploy/.env exec backend \
  python manage.py seed_demo --password "KuchliParol!2026"
```

Haqiqiy restoran uchun `seed_demo` ishlatmang; admin panelda katalog va xodimlarni kiriting. Birinchi adminni yaratish:

```bash
docker compose --env-file deploy/.env exec backend \
  python manage.py createsuperuser
# keyin rolini admin qilish:
docker compose --env-file deploy/.env exec backend \
  python manage.py shell -c "from core.models import User; u=User.objects.get(username='admin'); u.role='admin'; u.is_staff=True; u.is_superuser=True; u.save()"
```

## 5. HTTPS

Nginx konteyneri 80-portda ishlaydi. Variantlar:

**A. Tashqi Caddy (eng sodda):**

```caddyfile
restoran.example.com {
    reverse_proxy 127.0.0.1:8080
}
```

**B. Traefik / Cloudflare Tunnel** — 8080-portni ichki manzil sifatida bering.

**C. Sertifikatni Nginx ichida** — `frontend/nginx.conf` ga 443 server bloki qo'shing va `deploy/.env` da `HTTP_PORT=80` qiling.

HTTPS yoqilgach `COOKIE_SECURE=1` va `DJANGO_CSRF_TRUSTED_ORIGINS=https://...` bo'lishi shart.

## 6. Media va statik fayllar

- Mahsulot rasmlari `media_data` volume'ida; Nginx ularni `/media/` orqali beradi.
- Django admin statikasi WhiteNoise orqali `/static/` da; Nginx proksi qiladi.
- Yangilanishdan keyin `collectstatic` entrypoint'da avtomatik bajariladi.

## 7. Backup va tiklash

Qo'lda:

```bash
docker compose --env-file deploy/.env exec backend python manage.py auto_backup --keep 14
```

Kunlik cron (hostda):

```cron
0 3 * * * cd /srv/restoran3d && docker compose --env-file deploy/.env exec -T backend python manage.py auto_backup --keep 14
```

Fayllar `backup_data` volume'ida (`/app/backups`). Yuklab olish uchun admin panel → Zaxira yoki:

```bash
docker compose --env-file deploy/.env exec backend ls -lh backups
docker cp $(docker compose --env-file deploy/.env ps -q backend):/app/backups/<fayl>.json ./backup.json
```

Tiklash **destruktiv** (avval yangi backup oling):

```bash
docker compose --env-file deploy/.env exec backend python manage.py restore_backup <fayl>.json --confirm
```

## 8. Yangilash

```bash
git pull
docker compose --env-file deploy/.env up -d --build
docker compose --env-file deploy/.env exec backend python manage.py migrate
```

Migratsiya entrypoint'da ham avtomatik ishlaydi; qo'lda takrorlash zarar qilmaydi.

## 9. Skalash va monitoring

- Daphne bitta jarayon; ko'p yadro uchun bir nechta backend replika + Nginx `upstream` yoki tashqi load balancer. WebSocket sticky bo'lishi shart emas, chunki Redis channel layer ishlatiladi.
- Health endpoint: `GET /api/health/`.
- Loglar: `docker compose logs backend`; fayl logi `backend/logs/app.log` (volume qo'shilsa).
- Redis `maxmemory-policy allkeys-lru` bilan sozlangan; sessiya/cache uchun yetarli.

## 10. Xavfsizlik checklist

- [ ] `DEBUG=0`, kuchli `SECRET_KEY`, noyob DB paroli
- [ ] HTTPS + `COOKIE_SECURE=1`
- [ ] `ALLOWED_HOSTS` faqat haqiqiy domenlar
- [ ] Demo hisoblar paroli almashtirilgan yoki o'chirilgan
- [ ] PostgreSQL porti tashqariga ochilmagan (compose'da `ports` yo'q)
- [ ] Backup'lar shifrlangan joyda saqlanadi va muddatli tekshiriladi
- [ ] Audit loglar monitoringga ulangan
- [ ] `deploy/.env` git'ga qo'shilmagan
