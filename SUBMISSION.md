# SUBMISSION · P28 · Fleseriu Stefan

- Live URL: https://companywatch-sf.austriaeast.cloudapp.azure.com
- Repo: https://github.com/Fleseriu-Stefan/p28-companywatch
- Conturi de test: Căutarea, profilul firmei, compararea edițiilor și exporturile sunt disponibile fără cont. Salvarea unei vizualizări necesită autentificare și va fi demonstrată live la susținere cu un cont de curator.
- Rulare locală: `docker compose up` (vezi [README](README.md#rulare-locală-în-5-minute))
- Comanda de teste: `python3 scripts/verify.py`
- Client real: tatăl meu, contabil ([INTERVIEW.md](INTERVIEW.md))
- Variabile: dataset ONRC `OD_FIRME.CSV`, cheia naturală EUID, întrebarea contabilului: „Înainte de a începe o colaborare comercială, cum pot verifica rapid dacă o firmă este activă, ce modificări relevante a înregistrat și ce informații publice există despre situația sa financiară?”
- Video: TODO

## Self-check Definition of Done

| Item DoD | Status | Dovadă |
|---|---|---|
| Minim 2 versiuni reale ale dataset-ului sunt încărcate pe live, cu rapoarte de calitate și changelog între ele. | OK | [Versiuni live și indicatori de calitate](https://companywatch-sf.austriaeast.cloudapp.azure.com/api/web/v1/versions): 19.10.2026 cu 120.000 rânduri acceptate, 04.11.2026 cu 120.163. [Rapoarte și reconciliere](DATA.md#calitatea-edițiilor-publicate) (`DATA.md:66)). [Changelog live](https://companywatch-sf.austriaeast.cloudapp.azure.com/editii), [sumar verificat](https://companywatch-sf.austriaeast.cloudapp.azure.com/api/web/v1/diff/summary) și [PR #21](https://github.com/Fleseriu-Stefan/p28-companywatch/pull/21). |
| O schimbare de schemă simulată (fixture) oprește publicarea și propune mapare (test). | OK | `test_renamed_column_requires_curator_and_revalidation` (`backend/tests/test_schema_review.py:52`) redenumește `CUI` în `Cod fiscal`, verifică maparea sugerată și răspunsul 409 la încercarea de publicare înainte de validare. [PR #16](https://github.com/Fleseriu-Stefan/p28-companywatch/pull/16). |
| API-ul e documentat OpenAPI, cu chei și rate limit funcționale; o vizualizare salvată are URL stabil. | OK | [OpenAPI live](https://companywatch-sf.austriaeast.cloudapp.azure.com/openapi.json) publică schema cheii. La **30.11.2026, 15:46:00 UTC**, proprietarul proiectului a verificat [endpointul extern](https://companywatch-sf.austriaeast.cloudapp.azure.com/api/v1/versions) cu o cheie validă. Din **61 de cereri**, primele 60 au primit `200`, iar cererea 61 a primit `429` cu `Retry-After: 58` secunde. Revocarea cheii a returnat `204`. `test_key_windows_and_concurrent_admission` (`backend/tests/test_api_access.py:14`, [PR #15](https://github.com/Fleseriu-Stefan/p28-companywatch/pull/15)) verifică limita în MySQL izolat. [Vizualizarea salvată live](https://companywatch-sf.austriaeast.cloudapp.azure.com/v/484d20150978246190dd0176) se deschide fără autentificare și păstrează ediția din 04.11.2026. `test_saved_search_is_public_and_pinned_after_publication` (`backend/tests/test_public_api.py:161`, [PR #20](https://github.com/Fleseriu-Stefan/p28-companywatch/pull/20)) verifică păstrarea ediției după o nouă publicare. |
| Diff-ul pe dataset-ul real rulează sub 30 de secunde (măsurat). | OK | Diff-ul SQL complet pe două ediții reale de 120.000 și 120.163 de rânduri a durat **1,624 s, 1,679 s și 1,690 s** în cele trei rulări pe MySQL local. Comanda, mediul și planul SQL sunt în [rezultatele Q-010](docs/M2.1-BENCHMARK.md#rezultate-q-010--2026-10-19--2026-11-04) (`docs/M2.1-BENCHMARK.md:79`, [PR #12](https://github.com/Fleseriu-Stefan/p28-companywatch/pull/12)). |
| Utilizatorul intervievat a primit răspuns la întrebarea lui din dashboard; reacția e în INTERVIEW.md. | PARTIAL | Contabilul a acordat **8/10** după demonstrația live. În urma feedback-ului, „Compară ediții” afișează „Firma în registru” cu „Da” / „Nu” și „Nu mai apare în registru”, cu o explicație despre limitele exportului ONRC. Statutul de activitate și datele financiare lipsesc din `OD_FIRME.CSV`. [INTERVIEW.md §8](INTERVIEW.md#8-feedback-după-demonstrație) · [PR #39](https://github.com/Fleseriu-Stefan/p28-companywatch/pull/39). |

## Ce nu am terminat și de ce

- Linkul video rămâne TODO. Reacția contabilului după demonstrația live este consemnată în [INTERVIEW.md §8](INTERVIEW.md#8-feedback-după-demonstrație).
- Cererile Azure → data.gov.ro expiră. Verificarea zilnică salvează motivul eșecului, iar ingestia și publicarea se fac manual local, urmate de dump și restaurare. [Limitarea sursei](DATA.md#verificarea-sursei-și-limitarea-din-azure).
- CSV și XLSX sunt disponibile pentru căutări. Exportul comparațiilor și al agregatelor rămâne neimplementat. Strada și numărul există în fișierul sursă, dar sunt excluse din proiecția publicată. Statutul de activitate și datele financiare și fiscale necesită alte surse. [INTERVIEW.md §8.4](INTERVIEW.md#84-ce-am-făcut-cu-feedback-ul) · [Dicționar și limite](https://companywatch-sf.austriaeast.cloudapp.azure.com/despre-date).

## Cum verifici twist-ul în 2 minute

1. Deschide [Swagger UI pe live](https://companywatch-sf.austriaeast.cloudapp.azure.com/docs) și caută `GET /api/v1/curator/schema-reviews` și `POST /api/v1/curator/versions/{version_id}/publish`. Simularea este în [testul cu fixture](https://github.com/Fleseriu-Stefan/p28-companywatch/blob/dd179755104f8035c5ddaf5d15e5eeec71ae525d/backend/tests/test_schema_review.py#L52), rulat pe MySQL izolat. Verifică în test propunerea `cui → Cod fiscal` și blocarea publicării cu 409. Edițiile reale de pe live rămân datele de demonstrație.
2. Pe [pagina principală live](https://companywatch-sf.austriaeast.cloudapp.azure.com), caută CUI `50629610` și deschide profilul. La „Unde era firma la o anumită dată”, selectează **19.10.2026** pentru București, apoi **04.11.2026** pentru Brașov. Verifică ediția sursă afișată la fiecare dată.
3. În [Compară ediții](https://companywatch-sf.austriaeast.cloudapp.azure.com/editii), selectează **19.10.2026 → 04.11.2026**. Verifică cele 913 adăugări, 750 eliminări și 20 modificări în [sumarul live](https://companywatch-sf.austriaeast.cloudapp.azure.com/api/web/v1/diff/summary) și deschide categoria „Modificate” pentru valorile vechi și noi.
