# 07 — Sprzęt: pojemniki, etykiety, drukarki

## Etykiety — decyzja

> **Aktualizacja 2026-11-18 (ADR-040):** kupiona **Brother QL-700** (USB, ~339 zł) zamiast QL-810W — USB obsługuje program stanowiska na `192.0.2.170`, więc sieć nie była potrzebna. Rolki: DK-22210 (29 mm, torebki), DK-22214 (12 mm), 62 mm z zestawu; zamienniki Specmark. Druk z karty części w hubie. Niżej zapis rozważań sprzed zakupu.

Zgodnie z ADR-010: **start na papierze A4.** Part-DB ma system etykiet obsługujący `STORELOCATION`, więc w M3 konfigurujemy profil, a nie piszemy generatora. Zakup drukarki rozważamy w M5, po miesiącu realnego użytkowania.

Powód jest prosty: kupno drukarki przed sprawdzeniem, czy skanowanie wejdzie w nawyk, to dokładnie ten typ zakupu, który potem leży w kartonie — czyli problem, który ten projekt ma zwalczać.

## Ostrzeżenie zakupowe

**Dymo LabelWriter 550 — odradzam.** Ma układ scalony w rolce etykiet, który blokuje tańsze zamienniki. Eksploatacja wychodzi wyraźnie drożej niż w serii 450.

## Porównanie drukarek

Ceny orientacyjne, rynek polski, do zweryfikowania przed zakupem.

| Model | Cena ~ | Za | Przeciw |
|---|---|---|---|
| **Dymo LW 450 / 450 Turbo** (używana) | 150–300 zł | rolki bez chipa, tanie zamienniki, dobrze udokumentowana | model wycofany — tylko z drugiej ręki, USB |
| **Brother QL-810W / QL-820NWB** | 450–800 zł | otwarty sterownik `brother_ql`, taśma ciągła DK o dowolnej długości, **interfejs sieciowy** | druk przez CUPS, profil etykiety do skonfigurowania |
| **Niimbot D110 / B1** | 90–180 zł | tanio, Bluetooth, małe etykiety pasują na przegródki gridfinity | zamknięty protokół (sterowanie przez odtworzony `niimprint`), etykiety tylko oryginalne, drukujesz z telefonu a nie z serwera |
| **Phomemo M110** | 150–250 zł | jak Niimbot, biblioteki Pythona istnieją | te same ograniczenia co Niimbot |
| **Zwykła A4 + taśma** | 0 zł | już jest | dłubanina przy dokładaniu pojemników |

## Kryterium, które przeważa: interfejs sieciowy

System stoi w kontenerze LXC (ADR-012). Przepuszczenie USB do kontenera to osobna warstwa problemów — konfiguracja hosta Proxmox, zrywanie połączenia po restarcie, ponowne mapowanie po migracji.

**Drukarka z WiFi lub ethernetem omija to całkowicie.** Dlatego jeśli dojdzie do zakupu, rekomendacja to **Brother QL-810W** — sieciówka plus otwarty sterownik.

Alternatywa dla Dymo: podpiąć ją do jakiegokolwiek hosta z CUPS i drukować po sieci. Działa, ale to dodatkowy element w łańcuchu, który potrafi paść.

## Kody QR na pojemnikach

- Treść kodu: ścieżka lokalizacji, np. `A/A3/07`. Krótka, więc kod jest gęsty i skanuje się z ręki.
- Format: QR, nie DataMatrix — lepiej obsługiwany przez skanery przeglądarkowe.
- Rozmiar minimalny: 15 × 15 mm. Mniejsze nie łapią się przy słabym świetle warsztatowym.
- Pod kodem **czytelny tekst** tej samej ścieżki. Gdy telefon padnie, dalej wiesz, co trzymasz.
- Arkusz A4: siatka pod typowe naklejki samoprzylepne, plus wariant do wycięcia i przyklejenia taśmą.

## Pojemniki

**OTWARTE (O-5):** decyzja po obejrzeniu tego, co już jest w warsztacie.

Do rozważenia:
- **Gridfinity** (druk 3D) — modularne, skalowalne, ale wymaga drukarki 3D i dużo godzin druku.
- **Organizery z przegródkami** (Allegro/Leroy) — tanio, od ręki, przegródki nieprzestawne.
- **Woreczki strunowe w kuwetach** — najtaniej, dobre dla biernych, kiepskie dla modułów.

Zalecenie: nie kupuj nic nowego na start. Użyj tego, co jest, i naklej numery. Taksonomia lokalizacji z [`04-model-danych.md`](04-model-danych.md) opisuje **układ fizyczny**, więc dostosuje się do dowolnych pojemników.

## Telefon

Wymagania dla PWA:
- Przeglądarka z `getUserMedia` — każda współczesna.
- **Połączenie HTTPS** — bez tego aparat nie ruszy (ADR-009).
- Klawiatura z dyktowaniem po polsku — Gboard ma.

Nie potrzeba instalowania aplikacji. PWA dodaje się do ekranu głównego i zachowuje jak natywna.
