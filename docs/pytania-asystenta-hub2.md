# Pytania od asystenta w czacie (P8.1, etap 8C)

Projekt spisany przed kodem serwera. Zakres: serwer (`bom_agent/`) i umowa z interfejsem hub2.
Interfejs (`pwa/hub2/`) robi osobny pomocnik według rozdziału 10. Stary interfejs `pwa/hub/`
się nie zmienia; wszystkie zmiany na serwerze są dopiskami.

## 1. O co chodzi

Asystent (oba silniki: API na hubie i program na komputerze przez MCP) przy pracy trafia na
wątpliwość, od której zależy, co zostanie zapisane: „te 12 pasków to jedna taśma czy 12 części?”,
„to ta sama część co #126?”. Dziś ma do wyboru tylko zgadnąć albo ustawić `needs_review`. Od teraz
może zostawić **pytanie** przypięte do rzeczy: tekst, 2–4 gotowe odpowiedzi i ewentualnie pole
„inne…”. Człowiek widzi licznik na przycisku czatu, a w czacie karty pytań; jedno stuknięcie
odpowiada. Odpowiedź jest zapisana, widać ją w Historii i:

- **(a) wraca do asystenta** przy następnym przebiegu dla tej rzeczy (rozdział 5), albo
- **(b) przy prostym „tak/nie”** pytanie niesie opisaną zmianę z krótkiej, bezpiecznej listy
  (rozdział 6); „Tak” wykonuje ją jako zwykły zapis z „Cofnij”.

Istniejących ok. 300 części „do sprawdzenia” (`needs_review`) **nie** zamieniamy na pytania.

## 2. Model danych (migracja 23 w `hub.db`, tylko dopiski)

Tabele są w bazie huba (`hub.db`), obok Historii, bo odpowiedź ma być wpisem Historii i cofać się
razem ze zmianą z (b). Mechanizm: lista `MIGRATIONS` w `bom_agent/store/sqlite_schema.py`
(numer = `PRAGMA user_version`), nowa pozycja 23. Tabele **nie** mają wyzwalaczy historii — wpis
Historii pisze sam moduł pytań, tylko przy odpowiedzi (rozdział 8).

```sql
CREATE TABLE assistant_question (
    id INTEGER PRIMARY KEY,
    created_at TEXT NOT NULL,           -- ISO UTC
    source TEXT NOT NULL DEFAULT 'mcp', -- api (silnik na hubie) | mcp (program na komputerze, sesja)
    job_id INTEGER,                     -- zlecenie, przy którym padło pytanie (gdy asystent je podał)
    text TEXT NOT NULL,                 -- treść pytania, do 300 znaków
    norm TEXT NOT NULL,                 -- treść znormalizowana (do odsiewania powtórek)
    things_key TEXT NOT NULL,           -- posortowane "kind:id" rzeczy, po przecinku (powtórki)
    answers_json TEXT NOT NULL,         -- ["Jedna taśma", "12 osobnych części"]
    allow_other INTEGER NOT NULL DEFAULT 0,
    confirms INTEGER,                   -- numer odpowiedzi, która potwierdza to, co asystent już zaproponował
    action_json TEXT NOT NULL DEFAULT '',  -- (b): {"kind": "...", "params": {...}, "title": "...", "lines": [...]}
    part_id INTEGER,                    -- gdy pytanie dotyczy dokładnie jednej części (filtr Historii części)
    status TEXT NOT NULL DEFAULT 'open',   -- open | answered | withdrawn | expired
    answer TEXT,                        -- tekst wybranej odpowiedzi albo wpisany w „inne…”
    answer_index INTEGER,               -- numer przycisku (0…3) albo NULL dla „inne…”
    answered_at TEXT,
    answered_by TEXT,                   -- 'person'
    batch TEXT NOT NULL DEFAULT '',     -- partia Historii odpowiedzi (cofanie)
    effect_json TEXT NOT NULL DEFAULT '',  -- co odpowiedź zrobiła (rozdział 5/6)
    withdrawn_reason TEXT NOT NULL DEFAULT '', -- person | done | gone | stale
    updated_at TEXT NOT NULL
);
CREATE INDEX assistant_question_status ON assistant_question(status);
CREATE TABLE assistant_question_thing (
    question_id INTEGER NOT NULL REFERENCES assistant_question(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,                 -- item | line | part | box
    ref INTEGER NOT NULL,               -- id pozycji kolejki / propozycji (linii) / części / miejsca
    code TEXT NOT NULL DEFAULT '',      -- jak to wołał asystent: P1193, #126, line 10231, M19/07
    PRIMARY KEY (question_id, kind, ref)
);
CREATE INDEX assistant_question_thing_ref ON assistant_question_thing(kind, ref);
```

Dlaczego osobna tabela rzeczy, a nie JSON: pytanie zbiorcze ma do 50 rzeczy, a „pytania o tę
część / tę pozycję” (karta, `part_details`, powtórki) to jedno zapytanie po indeksie.

Rodzaje rzeczy:

| `kind` | Co to | Jak je podaje asystent | Rzecz „żyje”, dopóki |
|---|---|---|---|
| `item` | rzecz w kolejce „Do dodania” | `P1193`, `item 842` | pozycja ma stan `pending`/`processing` |
| `line` | propozycja / linia zamówienia | `line 10231` | propozycja ma stan `pending` |
| `part` | część w magazynie | `#126` (także `P412` z torebki, gdy w kolejce nie ma takiego numeru) | część istnieje |
| `box` | pudełko albo przegródka | `box M19/07` | miejsce istnieje |

## 3. Stany i wygasanie

```
open ──odpowiedź──▶ answered ──„Cofnij” (tylko b) / cofnięcie w Historii──▶ open
  │
  ├─ „Pomiń” człowieka ───────────────▶ withdrawn (withdrawn_reason = person)
  ├─ żadna z rzeczy już nie żyje ─────▶ withdrawn (done: zatwierdzona/odrzucona; gone: skasowana)
  ├─ (b) zmiana już niemożliwa ───────▶ withdrawn (stale; np. miejsce już ustawione)
  └─ 14 dni bez odpowiedzi ───────────▶ expired
```

- **Leniwie, przy odczycie** (`sweep`): lista pytań liczy wycofanie i wygaśnięcie sama, zamiast
  podpinać się pod zatwierdzanie, odrzucanie i kasowanie w kilku miejscach kodu. Licznik woła ten
  sam przegląd, ale najwyżej raz na 20 s (w pamięci procesu), więc jest tani.
- Pytanie zbiorcze zostaje otwarte, dopóki **choć jedna** rzecz żyje; rzeczy już załatwione karta
  pokazuje jako „załatwione”.
- Pytanie (b) jest przy odczycie listy sprawdzane tą samą funkcją co przy „Tak” (`check` rodzaju
  zmiany). Gdy zmiana jest już niemożliwa albo nic by nie zmieniła — pytanie znika (`stale`).
- Stała `EXPIRE_DAYS = 14`: tyle zwykle leży rzecz w kolejce; starsze pytanie i tak trzeba by
  zadać od nowa na tym, co jest teraz.

## 4. Narzędzie MCP `ask_question`

Jedno nowe narzędzie w `bom_agent/mcp_server.py`, widoczne dla obu silników: silnik API ma je
w `BASE_TOOLS` (każdy rodzaj zleceń), program na komputerze dostaje je z serwera MCP huba.

```
ask_question(question: str, answers: list[str], about: list[str],
             allow_other: bool = False, confirms: int = -1,
             action: dict | None = None, job_id: int = 0) -> str
```

- `question` — jedno pytanie, do 300 znaków, po polsku (język magazynu).
- `answers` — 2–4 krótkie odpowiedzi (do 60 znaków każda), różne.
- `about` — rzeczy, których dotyczy: `"P1193"`, `"item 842"`, `"#126"`, `"line 10231"`,
  `"box M19/07"`; 1–50. Gołe `P…` to najpierw rzecz w kolejce, potem torebka części.
- `allow_other` — pozwól wpisać własną odpowiedź („inne…”, do 500 znaków).
- `confirms` — numer odpowiedzi (od 0), która potwierdza to, co już zaproponowałeś; wybranie jej
  tylko zapisuje odpowiedź (bez ponownego przebiegu). `-1` = żadna.
- `action` — (b): zmiana do wykonania po odpowiedzi 0 („Tak”). Kształt jak `propose_action`
  w czacie: `{"kind": "place", "part": "#126", "box": "M19/07"}`. Wtedy `answers` to dokładnie
  dwie odpowiedzi (domyślnie „Tak”, „Nie”), `allow_other` i `confirms` są niedozwolone;
  rzecz, której dotyczy zmiana (część, rzecz z kolejki, linia), hub dopisuje do `about` sam
  (`about` może być wtedy puste).
- `job_id` — numer zlecenia, przy którym pytasz (z nagłówka `take_jobs`), żeby było wiadomo skąd.

Odpowiedź narzędzia (zwykły tekst): `Pytanie #12 czeka na odpowiedź człowieka (P1193, P1194 …).
Odpowiedź dostaniesz przy następnym przebiegu: …` (zdanie zależy od rodzaju rzeczy, rozdział 5).
Odmowy (też zwykły tekst, zaczynają się od `ERROR:`): złe parametry; nieznana rzecz; rzecz już
nie czeka (zatwierdzona, odrzucona); **takie samo otwarte pytanie o te same rzeczy już jest**
(`#12`); **na takie samo pytanie już odpowiedziano** — wtedy odmowa podaje odpowiedź i datę, więc
asystent nie pyta drugi raz, tylko jej używa; człowiek pominął to pytanie („nie pytaj ponownie”);
zmiana (b) spoza listy albo niemożliwa teraz (powód z `check`); więcej niż 100 otwartych pytań.

Przykład pojedynczy:

```json
{"question": "Na zdjęciu P1193 widzę dwa podobne przełączniki. To ta sama część co #126 (SS12D00G3)?",
 "answers": ["Tak, ta sama", "Nie, inna część"], "about": ["P1193", "#126"], "confirms": 1, "job_id": 41}
```

Przykład zbiorczy:

```json
{"question": "Te 12 pasków z klasera to jedna taśma (jedna część), czy 12 osobnych wartości?",
 "answers": ["Jedna taśma", "12 osobnych części"], "allow_other": true,
 "about": ["P1201", "P1202", "P1203", "P1204", "P1205", "P1206", "P1207", "P1208", "P1209", "P1210", "P1211", "P1212"]}
```

Przykład (b):

```json
{"question": "#126 leży luzem, a jego torebka P412 jest w M19/07. Włożyć go do M19/07?",
 "answers": ["Tak", "Nie"], "about": ["#126"], "action": {"kind": "place", "part": "#126", "box": "M19/07"}}
```

## 5. Jak odpowiedź (a) wraca do asystenta

Tekst, który dostaje asystent (dla każdej rzeczy pytania):
`Odpowiedź człowieka na pytanie asystenta: „<pytanie>” → „<odpowiedź>”` + przy pytaniu zbiorczym
`(pytanie dotyczyło razem: P1201, P1202 …)`. Odpowiedź człowieka ma tę samą wagę co jego notatka:
wygrywa z obrazem.

| Rzecz | Co robi odpowiedź | Blokada zleceń |
|---|---|---|
| `item` z czekającymi propozycjami | to samo co „Rozpoznaj ponownie ze wskazówką” (`ProposalReviewer.reanalyse`): tekst dopisany do notatki rzeczy, czekające propozycje odrzucone, rozpoznanie zlecone, asystent budzony | zlecenie rozpoznania jest jedno na rzecz (`recognize_requested_at`) — nie dubluje się |
| `item` bez propozycji, rozpoznanie nie zlecone | tekst do notatki + zlecenie rozpoznania + budzenie | jw. |
| `item` bez propozycji, rozpoznanie już zlecone (czeka albo trwa) | **tylko** tekst do notatki: nowego zlecenia nie ma, odpowiedź czeka i przyjdzie z najbliższym przebiegiem (czyta notatkę przy `take_jobs`) | zlecenie otwarte = nie zlecamy drugiego |
| `item`, odpowiedź = `confirms` | tylko zapis odpowiedzi; propozycje zostają do zatwierdzenia | — |
| `line` (linia zamówienia) | tekst dopisany do notatki propozycji (`ProposalStore.edit`, pole `note`) — widać go przy zatwierdzaniu linii; zamówienia nie rozpoznaje się od nowa (tak samo jak w czacie) | — |
| `part` | zlecenie `review` („Przeanalizuj ponownie”) z tekstem jako notatką, przez `assistant_jobs.ask_review`; asystent budzony | gdy asystent już ma wzięte `review` tej części (`job_lock`), zlecenia nie ma: odpowiedź dostaje stan `waiting` i hub zleca ją przy następnym przeglądzie, gdy blokada puści; czekające (nie wzięte) `review` z inną notatką jest zastępowane, jak zawsze — więc tekst odpowiedzi dokleja się do jego notatki |
| `part`, odpowiedź = `confirms` | tylko zapis | — |
| `box` | tylko zapis | — |

Niezależnie od tego **`part_details`** pokazuje na końcu „Odpowiedzi człowieka na Twoje pytania”
(do 5 najnowszych dla tej części) i „Otwarte pytania” — więc asystent, który i tak czyta część,
widzi odpowiedź, a nie pyta drugi raz. Pytanie o pudełko i każde inne odpowiedziane pytanie widać
też przez odmowę powtórki w `ask_question` (rozdział 4).

Znane ograniczenie: gdy przebieg rozpoznawania **trwa w tej chwili** i już przeczytał rzecz, nowa
notatka na niego nie zdąży; zobaczy ją dopiero „Rozpoznaj ponownie”. Hub nie wie, którą rzecz
przebieg właśnie bierze (to samo przybliżenie co w 8A).

## 6. Zmiany (b) — lista dozwolonych

Pytanie może nieść tylko jedną z tych zmian. To istniejące rodzaje kart czatu
(`chat_actions.REGISTRY`): ta sama walidacja (`check`), wykonanie (`execute`) i cofanie (`undo`),
które ekrany już mają. Nic, co kasuje, zleca płatną pracę albo jest nieodwracalne.

| `kind` | Co robi | Cofnij |
|---|---|---|
| `edit_part` | poprawia pola karty części (nazwa, opis, numer, producent, obudowa, montaż, kategoria, parametry) | przez Historię |
| `mark_checked` | oznacza część jako sprawdzoną | przez Historię |
| `place` | wkłada część do pudełka/przegródki albo przenosi | przez Historię |
| `fix_queue_card` | poprawia czekającą propozycję w kolejce (nazwa, opis, numer, kategoria, ilość, notatka) | uchwyt karty (poprzednie wartości) |
| `place_queue_item` | ustawia miejsce rzeczy z kolejki albo linii zamówienia | uchwyt karty (poprzednie miejsce) |

- Przy pytaniu serwer od razu sprawdza zmianę (`check`) i zapisuje jej znormalizowane parametry,
  tytuł i linie — człowiek widzi na karcie, co dokładnie się stanie (tekst huba, nie modelu).
- „Tak” (odpowiedź 0) sprawdza jeszcze raz na tym, co jest teraz, i wykonuje w **jednej partii
  Historii** razem z wpisem odpowiedzi; aktorem jest człowiek (`person`), bo to jego decyzja.
  Błąd w połowie cofa całą partię, a pytanie dostaje stan `withdrawn` (`stale`) z powodem.
- „Nie” (odpowiedź 1) tylko zapisuje odpowiedź.
- „Cofnij” na karcie: rodzaje z Historią cofają partię (zmiana i odpowiedź naraz — pytanie wraca
  jako otwarte); rodzaje kolejki cofają się swoim uchwytem, a potem hub przywraca pytanie.

## 7. Adresy dla hub2 (nowe)

Wszystkie bez modelu, działają także bez klucza API; tylko na własnej bazie huba (inaczej 409
`{"detail": "...", "code": "not_ready"}`). `lang` = `pl` (domyślnie) albo `en` — język tekstów
huba w odpowiedzi (tytuł i linie zmiany, nazwy rzeczy, wynik).

### `GET /api/hub/questions/count`

```json
{"open": 3}
```

Tani: jedno `COUNT` + przegląd najwyżej raz na 20 s.

### `GET /api/hub/questions?status=open&lang=pl&limit=50`

`status`: `open` (domyślnie) | `answered` (odpowiedziane w ostatnich 7 dniach, najnowsze
pierwsze) | `all`. Zawsze robi pełny przegląd przed odczytem.

```json
{"open": 1, "questions": [{
  "id": 12, "created_at": "2026-11-27T10:42:00+00:00", "source": "api", "job_id": 41,
  "text": "Te 12 pasków z klasera to jedna taśma, czy 12 osobnych wartości?",
  "answers": ["Jedna taśma", "12 osobnych części"], "allow_other": true, "confirms": null,
  "status": "open", "answer": null, "answer_index": null, "answered_at": null, "withdrawn_reason": "",
  "things": [{"kind": "item", "id": 851, "code": "P1201", "label": "P1201 · Rezystor 10kΩ 1206",
              "href": "#/add/item/851", "gone": false}],
  "collective": true,
  "action": null,
  "effect": null,
  "can_undo": false
}]}
```

Pytanie (b) ma `"action": {"kind": "place", "title": "Włożyć do M19/07", "lines": ["…", "Z: luzem → Do: M19/07"]}`.
`effect` po odpowiedzi: `{"state": "done" | "recorded" | "waiting" | "failed", "text": "Zrobione. Leży: M19/07"}`.
`href` rzeczy: część `#/part/126`, rzecz z kolejki `#/add/item/842`, linia `#/add/orders/<id zamówienia>`,
pudełko `#/box/<id>` (przegródka: `#/box/<id pudełka>?hl=<id przegródki>`).

### `POST /api/hub/questions/{id}/answer`

Ciało: `{"choice": 0}` (numer przycisku) **albo** `{"other": "tekst"}` (tylko gdy `allow_other`),
opcjonalnie `"lang"`. Odpowiedź: `{"question": <jak wyżej>, "open": 2}`.
Błędy: 400 (zły numer, puste/za długie „inne”, „inne” niedozwolone); 404; 409 gdy pytanie nie jest
już otwarte (tekst w `detail`, np. „Na to pytanie już odpowiedziano.”). Gdy zmiana (b) okazała się
niemożliwa, odpowiedź to 200 z pytaniem w stanie `withdrawn` i `effect.state = "failed"`
z powodem w `effect.text`.

### `POST /api/hub/questions/{id}/dismiss`

„Pomiń”: pytanie znika (`withdrawn`, powód `person`); asystent nie zada go drugi raz.
`{"question": …, "open": 2}`; 409 gdy nie jest otwarte.

### `POST /api/hub/questions/{id}/undo`

Tylko pytanie (b) w stanie `answered`, gdy `can_undo`. Cofa zmianę i przywraca pytanie jako
otwarte: `{"question": …, "open": 3}`. 409 gdy nie da się (np. później zmieniono to samo — tekst
z Historii).

## 8. Historia

Odpowiedź to czynność człowieka, więc jest wpisem Historii (`history`, aktor `person`, powód
`odpowiedź na pytanie asystenta #12`): jeden wiersz `entity = 'assistant_question'`, `op = 'update'`,
`before` / `after` = cały wiersz pytania przed i po odpowiedzi. Przy (b) wiersz jest w tej samej
partii co zmiana, więc w Historii to jedna pozycja („Część #126 — miejsce … · Pytanie asystenta”),
a jej cofnięcie cofa jedno i drugie. Cofnięcie w Historii odpowiedzi (a) przywraca pytanie jako
otwarte, ale **nie** cofa jej skutku (notatka dopisana, zlecenie złożone). Pytanie o jedną część
ma `part_id`, więc wpis widać też w Historii tej części (`GET /api/history?part=126`).
„Pomiń”, wycofanie i wygaśnięcie nie są w Historii — to nie zmiana magazynu.

## 9. Czat wie o pytaniach

- Notka tury (`ChatEngine.prepare`): gdy są otwarte pytania, dochodzi jedna linia, do 300 znaków:
  `open assistant questions: 3 — #12 "Te 12 pasków…" (P1201 +11); #13 "…" (#126); …`. Kody tylko
  tu, nie w stałej instrukcji (decyzja 8A).
- Stała instrukcja czatu dostaje jedno zdanie: pytania asystenta są kartami w tym panelu; na
  „jakie masz pytania?” wymień je z notki i powiedz, że odpowiada się przyciskiem na karcie; czat
  sam nie odpowiada za człowieka.
- Bez nowego narzędzia czatu: notka wystarcza na „jakie masz pytania?”, a nowe narzędzie
  kosztowałoby w każdej turze.

## 10. Dla interfejsu (hub2)

1. **Licznik na przycisku czatu.** `GET /api/hub/questions/count` przy starcie, przy powrocie
   karty na wierzch (`visibilitychange`), po każdej odpowiedzi/pominięciu/cofnięciu i co 60 s,
   gdy strona jest widoczna. `open > 0`: plakietka z liczbą na `#chat-fab` (do „9+”), etykieta
   przycisku dla czytnika ekranu z liczbą („Czat — 3 pytania asystenta”). Plakietka pojawia się
   i znika mechanizmem `fx.js`.
2. **Gdzie karty.** Po otwarciu panelu czatu, nad rozmową, sekcja „Pytania asystenta (3)” z kartami
   (`GET /api/hub/questions?lang=…`); zwijana, domyślnie rozwinięta, gdy są pytania. Pusta = brak
   sekcji. Ta sama lista po każdej zmianie licznika.
3. **Karta pytania.** Kolejno: tekst pytania; rzeczy jako znaczki-linki (`label`, `href`; jak
   znaczki odpowiedzi czatu). Pytanie zbiorcze (`collective`): pierwsze 3 znaczki + „i jeszcze 9”
   rozwijające pełną listę; rzecz `gone` przekreślona z dopiskiem „załatwione”. Pytanie (b): pod
   tekstem ramka z `action.title` i `action.lines` (jak karta „Zrób / Nie”). Na dole przyciski
   odpowiedzi w kolejności `answers`: przy (b) pierwszy („Tak”) główny, drugi cichy; przy (a)
   wszystkie ciche (żadna odpowiedź nie jest „domyślna”). Gdy `allow_other`: cichy przycisk
   „Inne…”, który rozwija pole tekstowe (do 500 znaków) z przyciskiem „Wyślij”. Mały cichy
   „Pomiń” w rogu. Pod spodem szara linia: „asystent · 27.11, 11:42” (`created_at`, źródło
   `source`: `api` → „asystent (API)”, `mcp` → „asystent na komputerze”).
4. **Jedno stuknięcie odpowiada.** `POST …/answer {"choice": i}`; przycisk w stanie „trwa” do
   odpowiedzi serwera; inne przyciski karty zablokowane. Bez okna potwierdzenia — także przy (b),
   bo karta już pokazuje, co się stanie, a jest „Cofnij”.
5. **Po odpowiedzi.** Karta zostaje na miejscu w wersji zwiniętej: „Odpowiedź: <answer>” i
   `effect.text` (np. „Rzecz wróciła do rozpoznania.”), znika z listy po zamknięciu panelu albo
   po 10 s (`fx.js`). Przy `can_undo`: przycisk „Cofnij” (`POST …/undo`) — po nim karta wraca do
   stanu otwartego. Przy `effect.state = "failed"`: tekst powodu i karta znika jak wyżej.
   Błąd 409: dymek z `detail` i odświeżenie listy.
6. **Teksty** w `pwa/hub2/i18n/pl.json` i `en.json` (oba): nagłówek sekcji, „Inne…”, „Wyślij”,
   „Pomiń”, „Cofnij”, „i jeszcze {n}”, „załatwione”, etykieta licznika, `hist.entity.assistant_question`
   („Pytanie asystenta” / „Assistant question”) dla Historii. W Historii wiersz pytania pokazuje
   `after.text` i `after.answer` („Pytanie asystenta · „Te 12 pasków…” → „Jedna taśma””).
7. Przyciski według `docs/przyciski-hub2.md`, powierzchnie i oba motywy według
   `docs/wyglad-hub2.md`, pojawianie się/znikanie przez `fx.js` (`docs/ruch-hub2.md`).

## 11. Co widzi stary interfejs

Nic nowego poza jednym: w Historii starego `/hub/` odpowiedź na pytanie pokaże się jako wiersz
z surowym kluczem `hist.entity.assistant_question` (interfejs jest zamrożony; ta sama kosmetyka co
`jobs.kind.recovery` w 8A). Żaden istniejący adres nie zmienia zachowania; zlecenia `review`
i rozpoznania powstałe z odpowiedzi wyglądają jak zwykłe.

## 12. Zmiana instrukcji bazowych (`bom_agent/instructions/base.md`, wersja 2026-11-27.1)

- Rozdział 4: zamiast „nie zadawaj pytań — nikt nie odpowie” — pytaj przez `ask_question`, nie
  czekaj na odpowiedź; dokończ partię tym, co pewne, a rzecz z pytaniem zostaw (bez propozycji
  albo z najlepszą propozycją i `confirms`).
- Nowy rozdział „Pytania do człowieka”: kiedy pytać (wątpliwość zmienia to, co zostanie zapisane:
  scalić czy rozdzielić, która z dwóch części, jedna rzecz czy kilka); jedno pytanie na jedną
  wątpliwość; nie pytaj o to, na co już odpowiada notatka człowieka albo dokument (zamówienie,
  faktura); zamiast wielu takich samych pytań — jedno zbiorcze; nie pytaj o wysokości, liczby
  sztuk ani dane elektryczne, które człowiek i tak dopisuje; gotowe odpowiedzi krótkie i
  rozłączne; zmiana (b) tylko do prostego „tak/nie”. Jak przychodzi odpowiedź (notatka rzeczy,
  zlecenie `review`, `part_details`, odmowa powtórki) i że ma wagę notatki człowieka.
- Prompt zadań silnika API (`assistant_api.PROMPT`): „nie zadawaj pytań w tekście — nikt go nie
  czyta; wątpliwość, od której zależy zapis, zostaw przez `ask_question`”.

Program na komputerze (`hobbylab-bench`, osobny katalog repozytorium) ma własną listę narzędzi
(`BASE_TOOLS` w `hobbylab_bench/assistant.py`) i własną kopię promptu: żeby jego przebiegi mogły
pytać, trzeba tam dopisać `ask_question` i to samo zdanie promptu — osobna zmiana poza tym
etapem. Sesja Claude Code z serwerem MCP huba ma narzędzie od razu.
