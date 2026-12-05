# Arxitektura

## Umumiy sxema

```
Flutter (Android/iOS) ─┐
Vue 3 SPA (admin/POS) ─┼─ HTTP /api  ──► Django REST Framework ──► PostgreSQL
QR menyu (public)     ─┘        │                 │
                                │                 └─ Redis (cache, session)
                                └─ WebSocket /ws/orders/ ─► Django Channels (Daphne)
```

- Bitta Django loyihasi ham HTTP, ham WebSocket xizmatini beradi (`daphne`, ASGI).
- Lokal rejimda SQLite + `InMemoryChannelLayer`; `POSTGRES_*` va `REDIS_URL` berilganda avtomatik PostgreSQL + Redis ishlatiladi.
- Nginx productionda statik SPA fayllarini beradi, `/api`, `/ws`, `/media`, `/static` ni backendga uzatadi.

## Backend qatlamlari

| Qatlam | Fayl | Vazifa |
|---|---|---|
| Models | `backend/core/models.py` | User, Category, Product, RecipeItem, Ingredient, RestaurantTable, Customer, Order, OrderItem, Payment, Transaction, StockMovement, AuditLog, Notification, RestaurantSettings |
| Services | `backend/core/services.py` | `create_order`, `transition_order`, `pay_order`, `refund_order`, stock harakatlari, WebSocket broadcast |
| Serializers | `backend/core/serializers.py` | 3 tilli nomlar, validatsiya, multipart retsept |
| Views | `backend/core/views/*.py` | REST ViewSetlar, public QR API, hisobotlar, backup |
| Permissions | `backend/core/permissions.py` | Rol → modul matritsasi, `ModulePermission` |
| Realtime | `backend/core/consumers.py` | `OrderConsumer`, JWT autentifikatsiya, guruh broadcast |
| Utilities | `backend/core/utils.py` | audit, tarjima matnlari, helperlar |

## Buyurtma hayoti

```
new ──accept──► accepted ──prepare──► preparing ──ready──► ready
  │                                                        │
  └──────────── cancel (admin/manager) ◄───────────────────┘
                                                           │
                                      pay (naqd/karta) ────┴──► completed
```

- Narxlar faqat serverda hisoblanadi (`Order.recalculate`): chegirma, xizmat haqi, yetkazish.
- Retsept bo'yicha ingredientlar ayiriladi; bekor qilishda qaytariladi.
- `completed` faqat to'langan buyurtmaga qo'llanadi; POS to'lovda `complete=true` bilan darhol yakunlaydi.
- `client_uuid` unique — tarmoq uzilishida qayta yuborilgan so'rov dublikat yaratmaydi (200 + mavjud buyurtma).
- Buyurtmalar o'chirilmaydi; faqat bekor qilinadi (audit uchun).

## Real-time

- Manzil: `ws://<host>/ws/orders/?ticket=<bir martalik ticket>`.
- Ticket: `POST /api/auth/ws-ticket/` (JWT `Authorization` bilan) → 30 soniya yashaydigan, bir marta ishlatiladigan qiymat; server faqat SHA-256 digest’ini saqlaydi.
- Query’da JWT (`?token=`) **qabul qilinmaydi**: URL manzillar proksi, brauzer va server loglariga tushadi. Har qayta ulanishda yangi ticket olinadi.
- Server `connected` xabarida foydalanuvchi va modullarni yuboradi.
- Hodisalar: `order.created`, `order.updated`, `order.paid`, `order.ready`, `order.cancelled` va bildirishnomalar.
- Vue store (`frontend/src/stores/realtime.js`) uzilishda eksponensial backoff bilan qayta ulanadi va revision counter orqali sahifalarni yangilaydi.
- Flutter (`mobile/lib/realtime.dart`) xuddi shu protokolni ishlatadi, 30 s gacha backoff bilan; har urinishda `ticketProvider` orqali yangi ticket oladi.

## Rollar va ruxsatlar

| Modul | ADMIN | MENEJER | KASSIR | AFITSANT | OSHXONA |
|---|---|---|---|---|---|
| dashboard | ✓ | ✓ | – | – | – |
| pos | ✓ | ✓ | ✓ | ✓ | – |
| orders | ✓ | ✓ | ✓ | ✓ | ✓ |
| products/categories | ✓ | ✓ | – | – | – |
| tables | ✓ | ✓ | ✓ | ✓ | – |
| staff | ✓ | – | – | – | – |
| kitchen | ✓ | ✓ | – | – | ✓ |
| customers | ✓ | ✓ | ✓ | ✓ | – |
| inventory | ✓ | ✓ | – | – | – |
| finance | ✓ | ✓ | ✓ | – | – |
| reports | ✓ | ✓ | – | – | – |
| backup | ✓ | – | – | – | – |
| settings | ✓ | – | – | – | – |
| audit | ✓ | – | – | – | – |

Har bir API so'rovi `ModulePermission` orqali tekshiriladi; frontend router guard faqat UX uchun, xavfsizlik serverda.

## Frontend tuzilishi

- `src/views/` — 17 sahifa (lazy import orqali code splitting).
- `src/stores/auth.js`, `ui.js`, `realtime.js` — Pinia.
- `src/i18n/{uz,ru,en}.js` — to'liq lug'atlar; `common.menu/next/table` kabi umumiy kalitlar.
- `src/api/http.js` — axios + JWT refresh interceptor.
- `src/styles/main.css` — design tokenlar, dark/light, responsive.
- POS va boshqa og'ir sahifalar alohida chunklarga bo'lingan (vendor 112 kB, i18n 54 kB, POS 15.6 kB — build natijasi).

## Flutter tuzilishi

- `lib/api.dart` — JWT, refresh, xatolarni tarjima qilish.
- `lib/app_state.dart` — session, til, tema, bildirishnomalar, WebSocket.
- `lib/screens/` — login, orders, order detail, POS, kitchen, profile.
- `lib/i18n.dart` — UZ/RU/EN lug'ati (Flutter SDKsiz, sof Dart).

## Xavfsizlik

- JWT access 8 soat, refresh 14 kun, rotation yoqilgan.
- Login throttle 12/min, public API 60/min.
- `AllowedHostsOriginValidator` WebSocket origin'ni tekshiradi; token query orqali, keyin `AuthMiddleware`.
- Barcha yozish amallari audit logga tushadi.
- Backup fayl nomlari path traversal'dan himoyalangan.
- Productionda HSTS, secure cookie, `DEBUG=0`, `SECRET_KEY` majburiy.
- POS narxlari va chegirmalar serverda qayta hisoblanadi — mijoz yuborgan summaga ishonilmaydi.
