# Restoran3D Mobile (Flutter)

Android va iOS uchun xodim ilovasi: login, buyurtmalar, POS, oshxona, bildirishnomalar, UZ/RU/EN va dark/light.

## Ishga tushirish

Flutter 3.50.1, JDK 17 va Android SDK 36 o'rnatilgan; `android/` va `ios/` platforma papkalari generatsiya qilingan. Yangi muhitda:

```bash
cd mobile
flutter pub get
flutter analyze
```

Keyin backend manzilini bering:

```bash
# Android emulyatori (default 10.0.2.2)
flutter run

# iOS simulyatori
flutter run --dart-define=API_URL=http://127.0.0.1:8000/api

# Real qurilma (telefon va kompyuter bir Wi-Fi'da)
flutter run --dart-define=API_URL=http://192.168.1.50:8000/api
```

Backend real qurilma uchun `0.0.0.0:8000` da ishga tushishi va `DJANGO_ALLOWED_HOSTS` da LAN IP bo'lishi kerak:

```bash
cd backend
../.venv/Scripts/python.exe manage.py runserver 0.0.0.0:8000
# .env: DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1,192.168.1.50
```

## Build

```bash
# Debug (lokal API bilan sinash)
flutter build apk --debug

# Release APK / Play Store bundle
flutter build apk --release --dart-define=API_URL=https://restoran.example.com/api
flutter build appbundle --release --dart-define=API_URL=https://restoran.example.com/api
flutter build ipa --release --dart-define=API_URL=https://restoran.example.com/api
```

Bu muhitda tekshirilgan natijalar:

- `flutter analyze` — **No issues found**
- `app-debug.apk` — 157 MB, `com.restoran3d.restoran3d_mobile`
- `app-release.apk` — 51.4 MB, minSdk 24, targetSdk 36, internet permission bor

Release APK hozircha **debug kalit bilan** imzolangan (sinov uchun). Play Store uchun `android/key.properties` va `signingConfigs` sozlang.

Android uchun release imzolash `android/key.properties` va `build.gradle` orqali sozlanadi. iOS uchun Xcode'da Team va bundle ID belgilanadi.

## HTTP (dev) sozlamalari

- Android 9+ cleartext HTTP'ni bloklaydi. Debug manifest (`android/app/src/debug/AndroidManifest.xml`) `usesCleartextTraffic="true"` bilan sozlangan; release'da HTTPS ishlating.
- iOS ATS uchun dev'da `Info.plist` ga `NSAppTransportSecurity → NSAllowsArbitraryLoads = true` qo'shing; productionda olib tashlang.

## Imkoniyatlar

| Ekran | Funksiya |
|---|---|
| Login | JWT login, til tanlash, xatolarni ko'rsatish |
| Buyurtmalar | Faol/yangi/tayyorlanmoqda/tayyor/yakunlangan filtrlari, real-time yangilanish, pull-to-refresh |
| Buyurtma tafsiloti | Mahsulotlar, izoh, to'lovlar, status o'tishlari, naqd/karta to'lovi, bekor qilish (admin/menejer) |
| POS | Kategoriya, qidiruv, savat, miqdor, stol, mijoz/telefon/manzil, zal/olib ketish/yetkazish, izoh, to'lov, chek raqami |
| Oshxona | Navbat, kutish vaqti, qabul qilish → tayyorlash → tayyor, 30 s polling + WebSocket |
| Profil | Hisob, rol, til, dark/light, server manzili, bildirishnomalar, chiqish |

Rollar backend modullariga qarab bottom navigation'ni avtomatik cheklaydi (masalan, oshxona xodimi faqat Oshxona va Buyurtmalar).

## Tuzilishi

```
lib/
  main.dart            MaterialApp, locale, theme
  config.dart          API_URL / WS manzili
  api.dart             HTTP + JWT refresh
  realtime.dart        WebSocket + reconnect
  app_state.dart       session, til, tema, bildirishnoma
  models.dart          User, Product, Category, Table, Order
  i18n.dart            UZ/RU/EN lug'ati
  theme.dart           Material 3 light/dark
  screens/             login, home, orders, detail, pos, kitchen, profile
  widgets/common.dart  money, status, empty/error
```

## Eslatma

Bu muhitda Flutter SDK o'rnatilmaganligi sababli ilova `flutter analyze`/`flutter build` bilan tekshirilmagan. Kod backend API sxemasiga mos yozilgan; platforma papkalarini `flutter create` bilan generatsiya qilgach, birinchi `flutter analyze` natijasiga qarab kichik tuzatishlar kerak bo'lishi mumkin.
