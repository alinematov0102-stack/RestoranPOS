# Vercel (frontend) + Render (backend) bilan deploy

> **Muhim:** Vercel faqat Vue frontend uchun mos. Django backend (WebSocket, Redis, PostgreSQL) Vercel'da
> ishlamaydi, chunki Vercel serverless va doimiy WebSocket ulanishini qo'llamaydi. Shuning uchun:
>
> - **Frontend** → Vercel (`frontend/` papkasi)
> - **Backend + PostgreSQL + Redis** → Render (`render.yaml`) yoki Railway / Fly.io / VPS

## 1. Git'ga yuklash

```bash
git init
git add .
git commit -m "Restoran3D"
git branch -M main
git remote add origin https://github.com/<user>/restoran3d.git
git push -u origin main
```

`.env` fayllari `.gitignore`da, parollar repoga tushmaydi. Push qilishdan oldin `git status` bilan tekshiring.

## 2. Backend → Render

1. Render → **New → Blueprint** → repo'ni tanlang. `render.yaml` Web service, PostgreSQL va Redis'ni yaratadi.
2. Dashboard'da quyidagilarni to'ldiring (avval Vercel manzilini bilmasangiz, vaqtincha `https://example.com` yozib, keyin yangilang):

| O'zgaruvchi | Qiymat |
|---|---|
| `CORS_ALLOWED_ORIGINS` | `https://<loyiha>.vercel.app` (bir nechta bo'lsa vergul bilan) |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | yuqoridagi bilan bir xil |
| `ADMIN_USERNAME` | birinchi admin logini |
| `ADMIN_PASSWORD` | kamida 10 belgi |

3. Deploy tugagach tekshiring: `https://<backend>.onrender.com/api/health/` → `{"status": "ok"}`.
   Birinchi admin `entrypoint.sh` orqali avtomatik yaratiladi (`create_admin`, demo ma'lumotsiz).

### Rasm va 3D fayllar saqlanishi

Render'da oddiy disk **har deploy'da tozalanadi**. Ikki yo'l bor:

- **Persistent disk** (`render.yaml`da yoqilgan, pullik instance kerak). `SERVE_MEDIA=1` bo'lsa Django `/media/` ni o'zi beradi.
- **S3-mos xotira** (Cloudflare R2, AWS S3, Supabase Storage). `S3_BUCKET`, `S3_ENDPOINT_URL`, `S3_ACCESS_KEY`,
  `S3_SECRET_KEY`, `S3_PUBLIC_DOMAIN` ni qo'shsangiz, yuklangan fayllar shu yerga tushadi va `render.yaml`dagi diskni olib tashlashingiz mumkin.

## 3. Frontend → Vercel

1. Vercel → **Add New → Project** → repo'ni tanlang.
2. **Root Directory:** `frontend`. Framework avtomatik **Vite** deb aniqlanadi (`vercel.json` tayyor, SPA yo'nalishlari ham sozlangan).
3. **Environment Variables:**

| Nom | Qiymat |
|---|---|
| `VITE_API_URL` | `https://<backend>.onrender.com/api` |
| `VITE_WS_URL` | ixtiyoriy; berilmasa `VITE_API_URL`dan `wss://...` olinadi |

4. Deploy. Keyin Vercel bergan domenni Render'dagi `CORS_ALLOWED_ORIGINS` va `DJANGO_CSRF_TRUSTED_ORIGINS` ga yozib, backend'ni qayta ishga tushiring.

## 4. Tekshiruv ro'yxati

- [ ] `/api/health/` ishlayapti
- [ ] Vercel saytida `ADMIN_USERNAME` bilan kirish mumkin
- [ ] Mahsulotga `.glb` yuklab, `/menu` sahifasida 3D ko'rinadi
- [ ] Yangi buyurtma oshxona ekranida real-time chiqadi (WebSocket)
- [ ] Redeploy'dan keyin rasm va 3D fayllar yo'qolmaydi (disk yoki S3)

## 5. Cheklovlar

- Render'ning bepul web instance'lari harakatsizlikda uxlaydi, birinchi so'rov sekin bo'ladi. Haqiqiy restoran uchun pullik tarif oling.
- Bepul ma'lumotlar bazalari muddati cheklangan bo'lishi mumkin. Joriy tariflarni Render sahifasida tekshiring.
- QR menyu havolalari frontend domenini ishlatadi (`/menu/<token>`).
