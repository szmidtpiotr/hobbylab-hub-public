# Profil projektów — do oceny przydatności części

Ten plik czyta asystent, kiedy ocenia część (ADR-028). To **przykład** — zastąp go listą
własnych projektów: dopisuj nowe, skreślaj zakończone, zmieniaj priorytety. Po zmianie warto
zlecić ponowną ocenę bazy.

**Wersja profilu: 2026-11-20** — zmień datę po każdej poprawce; oceny starsze od niej
hub pokaże jako „do przeliczenia”.

## Skala

| Ocena | Kiedy |
|---|---|
| ★★★ | Przyda się w **konkretnym projekcie z listy niżej** (podaj go) albo jest rzadkie/drogie i łatwe w użyciu. |
| ★★ | Ogólnie użyteczne w warsztacie: zasilanie, typowe złącza, popularne MCU i czujniki, standardowe tranzystory. |
| ★ | Mało przydatne: niszowe, przestarzałe, trudne do użycia (BGA, firmowe układy bez dokumentacji), albo na stanie jest już dużo takich samych. |

Zawsze jedno zdanie **dlaczego** — z nazwą projektu przy ★★★. Gdy na stanie jest już ≥ 10 sztuk
tej samej rzeczy, obniż ocenę o jeden stopień (chyba że projekt zużyje je szybko).

## Projekty aktywne (przykład)

- **Stacja pogodowa** — ESP32, czujniki temperatury, wilgotności i ciśnienia, zasilanie z ogniwa 18650.
- **Zasilacz warsztatowy** — przetwornice step-down, pomiar prądu (INA226), wentylator, radiatory.
- **Sieć LoRa** — moduły SX126x, anteny, złącza u.FL/SMA.
