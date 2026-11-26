# Backend → Railway, Frontend → Vercel

## 1. Backend (Railway)

1. Railway → **New Project → Deploy from GitHub repo** → repo'ni tanlang.
2. Service → **Settings → Build → Root Directory = `backend`** (Dockerfile avtomatik topiladi).
3. Project ichida **+ New → Database → PostgreSQL**, keyin yana **+ New → Database → Redis**.
4. Backend service → **Variables** (nomlari aynan shunday):

| O'zgaruvchi | Qiymat |
|---|---|
| `DJANGO_SECRET_KEY` | 50+ belgili tasodifiy matn |
| `DJANGO_DEBUG` | `0` (**majburiy**, default `1`) |
| `DATABASE_URL` | `${{Postgres.DATABASE_URL}}` (reference variable) |
| `REDIS_URL` | `${{Redis.REDIS_URL}}` |
| `SERVE_MEDIA` | `1` |
| `COOKIE_SECURE` | `1` |
| `DJANGO_TIMEZONE` | `Asia/Tashkent` |
| `ADMIN_USERNAME` / `ADMIN_PASSWORD` | birinchi admin (parol 10+ belgi) |
| `CORS_ALLOWED_ORIGINS` | `https://<loyiha>.vercel.app` |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | yuqoridagi bilan bir xil |

Reference variable'dagi `Postgres` / `Redis` o'rniga Railway'dagi servislaringizning haqiqiy nomini yozing.

5. **Settings → Networking → Generate Domain** (`xxx.up.railway.app`). Tekshiring: `https://xxx.up.railway.app/api/health/`.
6. **Settings → Volumes → Add Volume**, Mount Path = `/app/media`. Busiz rasm va 3D fayllar har deploy'da yo'qoladi.
   (Yoki Cloudflare R2 / S3 ishlating: `S3_*` o'zgaruvchilari, `docs/VERCEL_RENDER.md`.)

## 2. Frontend (Vercel)

Root Directory = `frontend`. Environment Variables:

- `VITE_API_URL` = `https://xxx.up.railway.app/api`
- `VITE_WS_URL` ixtiyoriy; berilmasa `VITE_API_URL`dan `wss://` olinadi.

Deploy bo'lgach Vercel domenini Railway'dagi `CORS_ALLOWED_ORIGINS` va `DJANGO_CSRF_TRUSTED_ORIGINS` ga yozing, backend avtomatik qayta ishga tushadi.

## 3. Tekshiruv

- [ ] `/api/health/` ishlayapti
- [ ] Vercel saytidan `ADMIN_USERNAME` bilan kirish mumkin
- [ ] Yangi buyurtma oshxonada real-time chiqadi
- [ ] Redeploy'dan keyin yuklangan rasm/3D fayl yo'qolmaydi
