# Eman Studio

**CRM'dan fayl yuklash** (sobiq Eman AutoSync) va **Stanokka fayl jo'natish** (sobiq GibLabPP') — bitta dasturda,
Telegram bot bilan. Muallif: **ziyoxoja-06**. Barcha huquqlar himoyalangan.

## Imkoniyatlar
- **3 til:** o'zbek, rus, ingliz — butun dastur va Telegram bot (`core/i18n.py`, lug'at `core/i18n_data.py`).
- **Stanok profillari** — har stanokka: CRM papkalari va filtrlari (status, kategoriya, fayl nomi), GibLab stanok nomi, natija papkasi.
- **Zanjir:** CRM'dan yuklash → GibLab postprotsessori orqali stanokka jo'natish. Qo'lda (har modul alohida) yoki avto (oraliq bilan; 0 — bir marta).
- **Navbat:** qo'lda, avto va bot buyruqlari ketma-ket bajariladi.
- **Tarix:** CRM yuklash, stanokka jo'natish va barcha amallar — filtr va Excel eksport.
- **Litsenziya:** Eman Kalit beradigan 8 xonali oylik kod (Eman AutoSync va GibLabPP bilan umumiy).
- **Foydalanuvchilar:** bosh admin / admin / foydalanuvchi; login bir marta, ekranni bloklash.
- **Telegram bot:** stanok tugmasi → buyurtma ID → fayl stanokka; admin menyusi.

## Tuzilma
```
main.py                     kirish nuqtasi (bitta nusxa)
core/      db, settings, stanoks, jobs (navbat), scheduler, history, auth, license(+licensing), migrate_old
modules/crm_yuklash/        CRM klienti va yuklash
modules/stanok_jonatish/    CDP (Chrome) + GibLab JS qadamlari + jo'natish
bot/telegram_bot.py         Telegram bot
ui/                         customtkinter oynalar
tests/                      test_f1, test_history, test_f2, test_f3, test_f4
license_hashes.py           Eman Kalit yozadi (oylik kod hashlari)
```
Ma'lumotlar: `%APPDATA%\EmanStudio\` (baza `eman_studio.db`, aktivatsiya).

## Yig'ish
1. Eman Kalit → "Kodlarni Eman Studio'ga yozish" → shu papka (`license_hashes.py` yangilanadi).
2. `EXE_yaratish.bat` — barcha testlarni o'tkazadi va `dist\EmanStudio.exe` ni yig'adi.

Testlar alohida: `python tests\test_f2.py` va h.k. (haqiqiy %APPDATA% ga tegmaydi).
