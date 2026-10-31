# Eman Studio — umumiy reja (kod yozishdan oldin kelishilgan struktura)

Ikki modul — **"CRM'dan fayl yuklash"** (sobiq Eman AutoSync) va **"Stanokka fayl jo'natish"** (sobiq GibLabPP')
— bitta exe ga birlashtiriladi; Telegram bot orqali ham boshqariladi. v1 zaxirasi:
`D:\document\_zaxira\EmanAutoSync_v1_2026-10-29.zip`.

## 1. Asosiy tushuncha — "Stanok" profili
Foydalanuvchi o'zi qo'shadi/tahrirlaydi/o'chiradi (cheklanmagan son). Har bir profil:

| Maydon | Ma'nosi |
|---|---|
| Nomi | "Sverleniya", "Frezerovka"… — Telegramda tugma bo'lib chiqadi |
| **CRM'dan fayl yuklash** qismi | solishtiriladigan papka, yuklash papkasi, status/kategoriya filtrlari, fayl nomi rejimi |
| **Stanokka fayl jo'natish** qismi | fayllar qayerdan olinadi, qaysi papkaga (stanokka) tashlanadi, GibLabPP' sozlamalari |
| Mavjud fayllar ustidan yozish | ha/yo'q (avto/qo'lda uchun; botda foydalanuvchidan so'raladi) |
| Avto rejimda ishtirok | ha/yo'q |
| Faol | ha/yo'q |

AutoSync'ning hozirgi barcha funksiyalari (filtrlar, nomlash, solishtirish) o'zgarmaydi —
faqat endi har bir stanok profili uchun alohida saqlanadi.

## 2. Ish oqimi
- **Zanjir:** "CRM'dan fayl yuklash" (stanok bo'yicha) → tugagach → "Stanokka fayl jo'natish" (yangi fayllarni stanokka).
- **Avto:** mijoz oraliqni belgilaydi (masalan har 10 daqiqa). Belgilamasa — "Ishga tushirish" bir marta zanjirni bajarib to'xtaydi.
- **Qo'lda:** "Faqat CRM'dan yuklash" va "Faqat stanokka tashlash" — har biri alohida, stanok tanlab.
- **Navbat (bitta ishchi):** avto, qo'lda va bot buyruqlari bitta navbatga tushadi; bir vaqtda bitta ish bajariladi,
  qolganlari kutadi. Bot buyrug'i band paytda kelsa — "navbatda N-o'rin" deb javob beriladi.

## 3. Telegram bot
- Stanok nomlari tugma bo'lib chiqadi → foydalanuvchi stanokni tanlaydi → buyurtma ID ni yozadi →
  navbatga tushadi → tizim shu ID ning .project faylini CRM'dan oladi → GibLabPP' stanokka tashlaydi →
  botdan "✅ fayl stanokka tashlandi" (yoki xato sababi) xabari keladi.
- Kirish: faqat login + parol bilan (admin yaratgan akkaunt). Telegram ID akkauntga bog'lanadi.
- Rollar:
  - **Bosh admin** — birinchi ishga tushirishda yaratiladi.
  - **Admin** — foydalanuvchi qo'shadi, bloklaydi, boshqalar parolini yangilaydi, o'z parolini o'zgartiradi.
  - **Foydalanuvchi** — faqat stanok tugmalari va o'z parolini o'zgartirish; "user qo'shish" tugmasi ko'rinmaydi.
- Bot Eman Studio dasturi ichida ishlaydi (kompyuter va dastur yoqiq bo'lishi kerak), token @BotFather'dan.

## 4. Desktop dasturga kirish
- Dastur ochilganda bir marta login + parol (bot bilan bir xil akkauntlar).
- Yuqorida "🔒 Ekranni bloklash" tugmasi — qayta ochish parol bilan; fon ishlari to'xtamaydi.
- Admin: stanoklar, sozlamalar, foydalanuvchilar, bot tokeni. Foydalanuvchi: ishga tushirish va tarix.

## 5. Tarix
- SQLite bazada; ikkita alohida bo'lim: **CRM'dan fayl yuklash tarixi** va **Stanokka fayl jo'natish tarixi**.
- Har yozuv: vaqt, stanok, buyurtma ID, fayl, holat, kim/qayerdan buyurdi (avto / qo'lda / bot: foydalanuvchi).
- Filtr (sana, stanok, ID, holat) va Excel'ga eksport.

## 6. Litsenziya
- Bitta oylik kod ikkala modulni ochadi; hozirgi Eman Kalit kodlari/hashlari o'zgarmaydi.
- Eski Eman AutoSync aktivatsiyasi va sozlamalari avtomatik ko'chiriladi.

## 7. Texnik tuzilma
```
eman_studio/
  main.py                 kirish nuqtasi, bitta nusxa ishlashi
  core/  db.py  auth.py  jobs.py (navbat+ishchi)  scheduler.py  licensing.py  settings.py
  modules/crm_yuklash/    "CRM'dan fayl yuklash" (AutoSync crm.py, sync.py dan)
  modules/stanok_jonatish/ "Stanokka fayl jo'natish" (GibLabPP' CDP logikasi Python'da)
  bot/telegram_bot.py     Telegram Bot API (long polling, qo'shimcha kutubxonasiz)
  ui/                     customtkinter: Boshqaruv, Stanoklar, Tarix, Foydalanuvchilar, Sozlamalar, Litsenziya
```
Baza jadvallari: `stanoks`, `users`, `jobs`, `history_crm`, `history_pp`, `settings`.
Parollar: PBKDF2 hash (ochiq saqlanmaydi). Ma'lumotlar: `%APPDATA%\EmanStudio\`.

## 8. Bosqichlar (har biri oxirida exe bilan tekshiruv)
| # | Ish | Natija |
|---|-----|--------|
| F1 ✅ | Skelet, baza, Stanoklar sahifasi, AutoSync'ni profillarga ko'chirish | stanok bo'yicha CRM yuklash ishlaydi (2026-10-30, `tests/test_f1.py`) |
| F2 ✅ | GibLabPP' ni ko'chirish, zanjir, navbat, jadval, tarix | avto/qo'lda to'liq zanjir (2026-10-30, `tests/test_f2.py`, `tests/test_history.py`; haqiqiy GibLab bilan sinov — foydalanuvchida) |
| F3 ✅ | Login/rollar, litsenziya, eski sozlamalarni ko'chirish | himoyalangan dastur (2026-10-30, `tests/test_f3.py`) |
| F4 ✅ | Telegram bot: kirish, stanok tugmalari, ID bo'yicha tashlash, admin menyusi | botdan boshqarish (2026-10-30, `tests/test_f4.py`; haqiqiy Telegram tokeni bilan sinov — foydalanuvchida) |
| F5 ✅ | Yakuniy exe, qo'llanmalar, zaxira | mijozga tayyor: `D:\document\Eman_Studio_tayyor`, zaxira `D:\document\_zaxira\EmanStudio_v1.0_2026-10-30.zip` |

## 9. GibLabPP' — qanday ishlaydi (kodi: `D:\document\giblabpp_src`, C# .NET 4)
- GibLabLocal veb-interfeysini (http://127.0.0.1:8081) yashirin Chrome orqali **CDP** (DevTools Protocol)
  bilan boshqaradi — ekran koordinatalarisiz.
- Kirish: GibLabLocal loyihalar papkasi ichidagi .project fayllar (masalan
  `D:\GibLabLocal\projects\2026\Октябрь\28\28ex\421464.project`) yoki ID ro'yxati.
- Har buyurtma: loyihani ochish → XNC → Постпроцессор → "Выделить все" → stanok (EXCITECH /
  CENTATEQ_310 / DRILLTEQ_HOMAG_H230 …) → Ok → stanok papkasida (`\\kroy-chil\EXITECH`) yangi fayllar
  paydo bo'lishini kutish → PP va loyihani yopish.
- "уже существуют" → sozlamaga ko'ra Перезаписать/Отмена; boshqa xabar → xato, chala fayllar o'chiriladi.
- Tarix: exe yonidagi `history.csv`. Litsenziya: Eman Kalit kodlari bilan bir xil (License.cs).

### Topilgan xato: "Файлы созданы успешно" oynasida qotib qolish
GibLab fayllarni yozgach brauzerning tizim `alert()` oynasini chiqaradi. Alert ochiq turganda sahifa
JS'i to'xtaydi → GibLabPP'ning holat so'rovi (`Runtime.evaluate`) javob olmaydi va oynani bosa olmaydi
(kod faqat GibLab'ning HTML oynalarini taniydi).
**Yechim:** (1) CDP'da `Page.enable` va `Page.javascriptDialogOpening` hodisasi kelganda darhol
`Page.handleJavaScriptDialog {accept:true}` yuborish; (2) zaxira sifatida sahifada `window.alert/confirm`
ni almashtirish. Qo'shimcha foyda: "Файлы созданы успешно" xabari — jo'natish tugaganining aniq belgisi,
fayllar barqarorlashishini kutmasdan keyingi buyurtmaga o'tish mumkin (tezroq).

## 10. Qabul qilingan qarorlar
- Nom: **Eman Studio**.
- Til: hammasi **Python**da bitta exe. GibLabPP'ning CDP qismi Python'ga ko'chiriladi
  (JS qadamlar o'zgarishsiz qayta ishlatiladi), C# versiya zaxirada qoladi.
- Stanok profili GibLabPP qismi uchun: **GibLab postprotsessor stanok nomi** (ro'yxatdan tanlanadi) +
  **natija papkasi**. CRM yuklash papkasi GibLabLocal loyihalar papkasi ichida bo'lishi shart
  (GibLab faylni faqat o'z papkasidan ochadi) — dastur buni tekshiradi.
- Telegramda bosh admin bor; u admin va foydalanuvchilarni yaratadi; oddiy foydalanuvchiga
  "user qo'shish" ko'rinmaydi; har kim o'z parolini, admin boshqalar parolini yangilaydi.

## 11. Javob berilgan savollar (2026-10-30)
1. **Botdan kelgan ID** avval AutoSync qismi orqali CRM'dan shu ID ning .project faylini yuklaydi —
   tanlangan stanok profilida saqlangan **CRM kategoriya filtri** bilan (masalan "Sverleniya" stanogi →
   faqat Сверление xizmati bor buyurtma). Shuning uchun har stanok profili o'z CRM filtrini saqlaydi.
   Buyurtmada bu kategoriya bo'lmasa — bot sababini aytadi va stanokka hech narsa ketmaydi.
2. **Desktop kirish:** dastur ochilganda bir marta login/parol. Yuqorida **"Ekranni bloklash"** tugmasi —
   xodim qo'lda bloklaydi, qayta ochish uchun parol kiritiladi. Bloklangan paytda ham navbat, avto rejim
   va bot ishlashda davom etadi (faqat oyna yopiq).
3. **Bot** faqat kompyuter va dastur yoqiq bo'lganda ishlaydi — ma'qul.

4. **Botdan kelgan ID uchun status filtri qo'llanmaydi** — faqat stanok profilidagi kategoriya tekshiriladi.
5. **Stanokda fayl allaqachon bo'lsa** — bot foydalanuvchidan so'raydi: "Fayllar mavjud. Ustidan yozilsinmi?"
   [✅ Ha, ustidan yoz] [❌ Yo'q, bekor qil]. Javob kelguncha bu ish navbatni band qilmaydi (boshqa ishlar davom etadi).
   Avto va qo'lda rejimda esa stanok profilidagi "Mavjud fayllar ustidan yozish" sozlamasi ishlaydi.
6. **Alert ("Файлы созданы успешно") xatosi** Eman Studio yozish davomida tuzatiladi (hozirgi GibLabPP.exe o'zgarmaydi).
7. **Modul nomlari** (eski dastur nomlari ishlatilmaydi):
   - Eman AutoSync → **"CRM'dan fayl yuklash"**
   - GibLabPP' → **"Stanokka fayl jo'natish"**

## 12. Ochiq savollar
Yo'q — reja to'liq. Kod faqat "boshla" buyrug'idan keyin, F1 bosqichidan.

## 13. F2 da qabul qilingan texnik qarorlar
- Zanjir va "Faqat stanokka jo'natish" faqat **shu dastur CRM'dan yuklagan va hali jo'natilmagan** fayllarni yuboradi
  (`history_crm.paths`), eski GibLabPP davridagi fayllarga tegilmaydi; xato bergan fayl ko'pi bilan 3 marta, 14 kun ichida.
  Boshqa fayllar — "Fayllarni tanlab jo'natish" orqali.
- Alert tuzatishi: CDP `Page.javascriptDialogOpening` → avtomatik `accept` + `window.alert` almashtiriladi;
  "Файлы созданы успешно" — tugash belgisi. Sahifa yuklanishi Page hodisalari bilan kutiladi, kontekst almashsa qadam qayta uriniladi.
- Tarix: 3 bo'lim (CRM, stanok, barcha amallar) + Excel (CSV, UTF-8 BOM, ';').

## 14. F3 qarorlari
- Litsenziya: Eman Kalit kodlari (v3 hash), `license_hashes.py` — `eman_studio` papkasida; kodlar Eman AutoSync va
  GibLabPP `activation.json` lari bilan umumiy (o'qiladi va yoziladi). Litsenziyasiz hech qaysi ish navbatda bajarilmaydi.
- Foydalanuvchilar: owner/admin/user, PBKDF2-SHA256 200k; 5 xato login → 60 s blok; bloklanganda Telegram uziladi.
  Admin boshqa adminni va bosh adminni boshqara olmaydi; rolni faqat bosh admin o'zgartiradi.
- Ekran bloki: oyna ustini qoplaydi, navbat/avto/bot ishlashda davom etadi; shu foydalanuvchi yoki admin ochadi.

## 15. F4 qarorlari
- Bot dastur ichida (long polling, `requests`), faqat shaxsiy chat; parol xabarlari darhol o'chiriladi.
- Menyu: faqat stanokka jo'natish sozlangan faol stanoklar; admin uchun "Foydalanuvchilar" va "Qo'shish".
- Buyurtma oqimi: navbatga `order` ishi (CRM'da `OrderSearch[id]` filtri, zaxira — sahifalar bo'yicha qidiruv;
  kategoriya tekshiriladi, status — yo'q) → stanokda fayl bo'lsa inline "Ha/Yo'q" (javob kutilganda navbat band emas)
  → `pp` ishi → natija xabari. Token sozlamalarda base64 bilan saqlanadi.

## 16. v1.1 (2026-10-31)
- Boshqaruv → **"Bugungi"**: har stanok bo'yicha bugun tashlangan UNIKAL buyurtmalar (qayta tashlash sanalmaydi),
  CRM'dan yuklanganlar, keyin tashlanmagan xatolar, oxirgi tashlash vaqti; JAMI qatori.
- Tarix: № tartib raqami, "Kim buyurdi" ustuni (`history_*.user`, baza v4), kalendar (dan–gacha, `tkcalendar`), "Bugun"/"Hammasi".
- Izdeliya tekshiruvi: `.project` dagi `<good typeId="product" name>` faqat `\w+` (harf, raqam, _) bo'lishi shart;
  aks holda fayl GibLab'ga ochilmaydi, "xato" yoziladi va Windows bildirishnomasi chiqadi (`core/notify.py`).

## 17. EmanStudioPro (rejalashtirilmoqda — kod "boshla"dan keyin)
Eman Studio nusxasi `D:\document\eman_studio_pro` da. Admin bir marta o'rnatadi, foydalanuvchilarni yaratadi va
**klon** chiqaradi — oddiy foydalanuvchilar uchun boshqa kompyuterlarga:
- klonda Foydalanuvchilar bo'limi yashirin, bot tokenini o'zgartirib bo'lmaydi (faqat ulanishni tekshirish);
- foydalanuvchilar hamma kompyuterda bir xil.
Muhim cheklov: bitta bot tokeni bilan faqat BITTA kompyuter xabar o'qiy oladi (aks holda "Conflict").

### Qarorlar (2026-10-31)
1. **Foydalanuvchilar:** klon ichiga klon paytidagi foydalanuvchilar shifrlab joylanadi (internetsiz). Admin yangi
   foydalanuvchi qo'shsa — yangi klon yoki "yangilash fayli" beriladi.
2. **Bot:** faqat admin kompyuteri xabar o'qiydi; klonlarda bot o'qimaydi, faqat ulanishni tekshiradi (getMe).
3. **Klonda qulf:** Foydalanuvchilar bo'limi yashirin, bot tokeni o'zgarmaydi, **Stanoklar bo'limi** tahrirlanmaydi
   (admin sozlagandek). CRM va GibLab sozlamalarini klonda o'zgartirish mumkin.
4. **3 til: o'zbek, rus, ingliz** — butun interfeys va Telegram bot. Til yon menyuda tanlanadi (UZ/RU/EN, eslab qolinadi);
   botda har foydalanuvchi /start da tilni tanlaydi (keyin menyudan o'zgartiradi). Avval Eman Studio'ga qo'shiladi,
   so'ng EmanStudioPro shundan nusxalanadi — ikkalasi ham 3 tilli bo'ladi.

### Bosqichlar
| # | Ish |
|---|-----|
| P1 ✅ | Eman Studio'ga 3 til (`core/i18n.py`, barcha oyna, bot, qo'llanma) + testlar |
| P2 ✅ | `eman_studio_pro` nusxasi, "klon" rejimi (bayroq + shifrlangan foydalanuvchilar/sozlamalar paketi) |
| P3 ✅ | Admin: "Klon yaratish" (papka: exe + shifrlangan klon fayli), klon cheklovlari, bot faqat adminda |
| P4 ✅ | Testlar, exe, qo'llanma, zaxira, GitHub (`eman-studio-pro`, private) |

## 18. v1.2 (2026-10-31): UI, 3 til, Pro
- UI: chiroyli sana tanlagich (tugma + kalendar oynasi), tarixda to'liq ma'lumot oynasi, holatlar nomi, ikki qatorli filtr;
  Boshqaruvda "Hammasi/Hech biri", "Tozalash", bo'sh holat matni; Stanoklarda "⧉ Nusxa"; Sozlamalarda CRM/GibLab/bot
  "Ulanishni tekshirish"; parol maydonida 👁; Ctrl+L — ekranni bloklash; Foydalanuvchilarda tugmalar holatga qarab.
- 3 til: `core/i18n.py` (`_()`, `tr()`, andozalar + ichma-ich tarjima), lug'at `core/i18n_data.py`; bazada matnlar o'zbekcha,
  ko'rsatishda o'giriladi. Bot: har foydalanuvchi tili (`users.lang`, baza v5). Test: `tests/test_i18n.py` (+ `tools/collect_strings.py`).
- Eman Studio Pro: `D:\document\eman_studio_pro`, klon `core/clone.py` (AES-GCM paket `klon.esc`), test `tests/test_clone.py`.
