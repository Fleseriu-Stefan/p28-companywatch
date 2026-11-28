# CompanyWatch · Draft 2 · specificație vizuală

Referință vizuală aprobată de proprietarul proiectului pe 28.11.2026, pentru
ecranele unității 1 (`DS-CW-registru`, `DS-CW-istoric`). Fișierele
`Start.dc.html`, `Rezultate.dc.html` și `Main.dc.html` din acest folder sunt
prototipul de referință (format Claude Design canvas: markup HTML + o clasă
JS mică pentru stare). Se folosesc ca referință vizuală și de interacțiune,
nu se copiază ca atare în aplicația React.

Structura, conținutul și comportamentul rămân cele din D-015 și D-010.
Se schimbă aspectul, navigarea și animațiile.

## Culori (tokens)

| Token | Light | Dark | Rol |
|---|---|---|---|
| `paper` | `#FBFBF8` | `#12151C` | fundalul paginii |
| `sheet` | `#FFFFFF` | `#1A1E27` | panouri, tabele, câmpuri |
| `ink` | `#1D2B5C` | `#AFC0FF` | accent unic: butoane principale, linkuri, focus, element activ |
| `ink-soft` | `#E9ECF6` | `#232B45` | fundal pentru element activ, hover, antet de tabel, căsuța valorii noi |
| `text` | `#1B1E24` | `#ECEEF2` | text principal |
| `muted` | `#5B6270` | `#A3A9B6` | etichete, metadate |
| `rule` | `#E3E5E0` | `#2A303C` | linii și chenare |
| `added` | `#2F7D5B` | `#7FD1A9` | firme apărute, ștampila „Prezentă în ediție” |
| `removed` | `#B23A55` | `#F2A1B4` | firme dispărute, valoarea veche tăiată |
| `removed-bg` | `#FBE7EC` | `#3A1C26` | insignă „Indisponibil” |
| `changed` | `#A15C07` | `#F5B860` | numărul de firme modificate |

Verificați contrastul WCAG AA în ambele teme pe ecranele finale.

## Tipografie

- Titluri: **Bricolage Grotesque** 700 (Google Fonts), letter-spacing negativ ușor.
  Titlul paginii de start `clamp(40px, 6vw, 72px)`, numele firmei
  `clamp(34px, 5vw, 56px)`, titluri de secțiune 26px.
- Text și controale: **Public Sans** 400/500/600, 16px, line-height 1.6.
- Cifre (CUI, date, numărători): `font-variant-numeric: tabular-nums`.
- Sentence case peste tot, fără etichete ALL CAPS.

## Formă și spațiu

- Colțuri: butoane și câmpuri 9–12px, panouri 16px, căsuțe de valoare 9px, pastile 999px.
- Ținte de atingere minim 44px. Focus vizibil: contur 2px `ink`, offset 3px.
- Lățime maximă 1440px; bara laterală 248px; conținut fluid; coloana „Date generale” 280px.
- Fără umbre decorative; singura umbră e la hover pe butonul principal.

## Navigare: bară laterală

Bară laterală stânga (248px), pe telefon urcă deasupra conținutului:

- **Companii:** Caută firme, Istoric observat
- **Date ONRC:** Compară ediții, Analiză, Vizualizări salvate
- **Resurse:** API și surse
- jos: rezumatul ediției curente (data, număr de firme)
- după autentificare (curator/admin): secțiunea **Administrare** (Calitate, Schemă, Acces)

Element activ: fundal `ink-soft`, text `ink`, `aria-current="page"`.
Bara de sus: logo, căutare compactă, buton de temă, „Autentificare” (după login: meniul contului).
Fără controalele de revizuire „Perspectivă”/„Stare” din Draft 1.

## Componente cheie

- **Căsuța valorii noi**: chenar 1.5px `ink`, fundal `ink-soft`, text `ink` 600,
  iconiță (localizare pentru județ/localitate, creion pentru denumire).
  Folosită în rezultate și în „Ce s-a schimbat”. Deasupra, etichetă mică:
  „Localitate nouă”, „Județ nou”, „Denumire nouă, fostă …”.
- **Valoarea veche**: culoare `muted`, tăiată cu linie `removed` de 2px.
- **Ștampila de stare**: pastilă cu contur 2px `added`, rotită -1.5°, punct care pulsează.
- **Selector de ediții**: „Ediția anterioară [▾] → Ediția curentă [▾]” deasupra tabelului.
- **Axa „Unde era firma la o anumită dată”**: edițiile ca puncte pe o axă,
  marcaj glisant cu data; dedesubt răspunsul (locul, insignă Observat/Indisponibil,
  „Valabil din … până la …”, sursa).
- **Rezumatul ultimului export** (pagina de start): două bare pentru ediții și
  numerele +apărute (`added`), −dispărute (`removed`), modificate (`changed`).

## Animații (doar ca răspuns la acțiuni + un moment la încărcare)

- Butoane: `scale(.96)` la apăsare, 120ms; contur/fundal la hover, 200ms.
- Câmpul de căutare: contur `ink` + inel `ink-soft` 4px la focus.
- Rând de rezultat la hover: fundal `ink-soft`, săgeata alunecă 4px, căsuța urcă 1px.
- „Arată câmpurile neschimbate”: deschidere lină (grid-rows 0fr→1fr, 350ms), săgeata se rotește.
- La deschiderea paginii firmei: căsuțele valorilor noi apar pe rând (opacity + 6px, 450ms, decalaj 180ms).
- Pagina de start: barele edițiilor se umplu (scaleX, 1s).
- Ștampila: punctul pulsează discret.
- `prefers-reduced-motion: reduce` oprește toate animațiile.

## Stări obligatorii pe fiecare ecran

gol, încărcare (schelete, layout stabil), eroare (mesaj + „Încearcă din nou”),
succes, text lung; light și dark; 360, 768 și 1440 px.
