# P28 — CompanyWatch

[Aplicația live](https://companywatch-sf.austriaeast.cloudapp.azure.com)

## Ce face aplicația

1. Validează ediții ale registrului ONRC și publică în MySQL snapshoturi versionate, cu rapoarte de calitate.
2. Caută firme după denumire sau CUI și afișează datele observate în ediția disponibilă la data aleasă.
3. Compară ediții în SQL și afișează firmele adăugate, eliminate sau modificate, cu valorile vechi și noi.
4. Oferă grafice filtrabile, linkuri către căutări sau analize salvate și export CSV/XLSX al căutării.
5. Expune datele printr-un API FastAPI documentat cu OpenAPI, cu chei și limite pentru accesul extern.

## Cele trei variabile personale

- **Dataset** — ONRC `OD_FIRME.CSV`, cu edițiile 19.10.2026 și 04.11.2026 publicate într-un subset reproductibil.
- **Cheie naturală** — EUID, folosit pentru identificarea aceleiași firme între ediții.
- **Întrebarea contabilului** — „Înainte de a începe o colaborare comercială, cum pot verifica rapid dacă o firmă este activă, ce modificări relevante a înregistrat și ce informații publice există despre situația sa financiară?” [Sinteza din interviu](INTERVIEW.md#4-problema-principală-identificată).

## Rulare locală în 5 minute

Ai nevoie de Git, Bash și Docker cu Compose v2. Într-un proiect Compose izolat, pornirea API-ului și a dashboard-ului a durat
aproximativ 20 de secunde cu imaginile și dependențele în cache. Prima
descărcare și primul build depind de conexiune.

```bash
git clone https://github.com/Fleseriu-Stefan/p28-companywatch.git
cd p28-companywatch
test -e .env || cp .env.example .env
chmod 600 .env
```

În [.env.example](.env.example) găsești valorile implicite pentru `MYSQL_DATABASE`,
`MYSQL_USER` și `API_PORT`. La o instalare nouă, completează `MYSQL_PASSWORD`
și `MYSQL_ROOT_PASSWORD` cu două valori distincte în fișierul privat `.env`
sau exportă-le în terminal. Pentru un volum existent folosește credențialele cu
care a fost inițializat. Compose citește automat `.env`.

```bash
COMPANYWATCH_M2_MIGRATE=1 docker compose -p companywatch-m2 up -d --build --wait --wait-timeout 180
```

Comanda pornește MySQL, aplică migrările și pornește API-ul. Verifică
[readiness](http://127.0.0.1:8000/health/ready) sau deschide
[Swagger UI](http://127.0.0.1:8000/docs). Dacă ai schimbat `API_PORT`, folosește
portul ales. Proiectul `companywatch-m2` are propriul volum, separat de
`companywatch_mysql_data`, volumul proiectului M1.

Pentru dashboard-ul local, pornește Vite în Docker, din același director.
Proxy-ul trimite cererile dashboard-ului către serviciul API din Compose.

```bash
docker compose -p companywatch-m2 run --rm --build --no-deps \
  -p 127.0.0.1:5173:5173 frontend node --input-type=module -e '
import { createServer } from "vite";
import react from "@vitejs/plugin-react";
const server = await createServer({
  configFile: false,
  plugins: [react()],
  server: {
    host: "0.0.0.0", port: 5173, strictPort: true,
    proxy: { "/api": "http://api:8000" }
  }
});
await server.listen();
'
```

Deschide [dashboard-ul local](http://127.0.0.1:5173). O bază nouă pornește fără
ediții. Pentru a încărca date local, urmează [ghidul ETL](docs/M2-ETL.md).
Pentru a explora imediat datele publicate și fluxurile de operator prin HTTPS,
folosește [aplicația live](https://companywatch-sf.austriaeast.cloudapp.azure.com).
Oprește Vite cu Ctrl+C și serviciile cu `docker compose -p companywatch-m2 down`.
Volumul MySQL se păstrează.

## Arhitectură

Dashboard-ul React/TypeScript este servit de Caddy pe Azure. FastAPI citește
versiunile publicate în MySQL. ETL-ul validează fișierele și pregătește versiuni
care trec prin revizuire și publicare explicită. Alembic gestionează migrările.

[Diagrama serviciilor Docker](docs/agents/ARCHITECTURE.md#m1-runtime-and-m2-components) ·
[Diagrama fluxului ETL și de publicare](docs/agents/ARCHITECTURE.md#m2-ingest-and-publication)

## Ce este gata și ce rămâne

- **Gata** — două ediții ONRC live cu 120.000 și 120.163 de firme acceptate, rapoarte de calitate, changelog, istoric observat, grafice filtrabile, căutări și analize salvate, export CSV/XLSX pentru căutări, OpenAPI și validarea schimbărilor de schemă cu aprobare înainte de publicare. [Dovezi de predare](SUBMISSION.md) · [Calitatea datelor](DATA.md#calitatea-edițiilor-publicate).
- **Limitarea Azure → data.gov.ro** — cererile din VM către data.gov.ro expiră. Verificarea zilnică înregistrează eroarea, pe care curatorul o vede la „Despre date”. Ingestia și aprobarea publicării rulează manual în mediul local. Baza cu versiunile publicate este transferată prin dump și restaurare pe Azure. [Procedura de transfer](docs/DEPLOY.md#2-dump-and-transfer-from-the-local-machine).
- **Rămâne** — verificarea cu o cheie validă și atingerea limitei pe live, reacția contabilului și videoclipul. Exporturile pentru comparații și agregate rămân neimplementate. Analiza financiară, verificarea fiscală/TVA, notificările și integrarea cu programe contabile sunt în afara scopului. [Limitele datelor](DATA.md) · [Scopul proiectului](docs/P28-REQUIREMENTS.md).

## Teste

```bash
python3 scripts/verify.py
```

Comanda verifică registrul de decizii, build-urile Docker, Ruff, pytest,
integrarea cu MySQL real, frontend-ul și pornirea, recuperarea și persistența
serviciilor. Folosește un proiect Compose izolat, cu credențiale temporare, și
îl curăță la final. [GitHub Actions](.github/workflows/ci.yml) rulează aceeași
comandă la push și la pull request.
