# Decisions — p28-companywatch

<!-- graffino-agentic:begin v1 -->
> Constraints the code must obey. Status: `approved` (obey) · `proposed` (do not
> build on it) · `superseded-by <ID>` (kept to explain old code).
> Adding or changing an entry needs the user's OK (AGENTS.md → The gate).
<!-- graffino-agentic:end -->

## Index
- D-001 · All application servers run in Docker
- D-003 · CompanyWatch technical stack
- D-005 · CompanyWatch requirements and dataset approval
- D-002 · Figma approval with versioned local design mocks
- D-006 · Approved ONRC development sources
- D-007 · ONRC parsing, candidate identity and minimal legal-entity scope
- D-008 · ETL version lifecycle, SQL diff and atomic publication
- D-009 · Mandatory final project scope
- D-010 · Observed company history
- D-011 · Application roles and access boundaries
- D-013 · Schema review and publication
- D-014 · Grouped ONRC aggregates
- D-015 · Main dashboard and export semantics
- D-016 · Docker verification on every push and on pull requests
- D-017 · Temporary delivery authorization through December 3
- D-018 · Reproducible ONRC EUID subset
- D-020 · Draft 2 design for the main ONRC workflow
- D-021 · Reproducible saved views
- D-022 · Private company visit history
- D-023 · Mobile navigation drawer

### [Onrc schema review](decisions/onrc-schema-review.md)
- D-019 · Later official ONRC editions and schema review

---

## D-001 · All application servers run in Docker
- **Status:** approved
- **Date:** 2026-11-06
- **Rule:** All application servers, including databases, API servers and web servers, run in Docker.
- **Why:** The professor requires Docker for every server used in the laboratory project.
- **Rejected:** No rejected alternative documented in the approval record.
- **Evidence:** Lab Setup.pdf, page 1, “Cum lucrăm la laborator”; user approval dated 2026-11-06. [`docs/agents/DECISIONS.md:19`](https://github.com/Fleseriu-Stefan/p28-companywatch/blob/ecba5e31d242987d2932ddf3a6ea96990c41436b/docs/agents/DECISIONS.md#L19), commit `ecba5e3`.
- **Source:** user · confidence high

## D-003 · CompanyWatch technical stack
- **Status:** approved
- **Date:** 2026-11-17
- **Rule:** Use React, TypeScript and Vite for the frontend; FastAPI for the backend; MySQL, SQLAlchemy, PyMySQL and Alembic for persistence; Docker Compose for application services. M1 supplies frontend structure and build tooling without visual UI pending D-002.
- **Why:** Establish the first technical milestone without assuming dataset structure or visual requirements.
- **Rejected:** No rejected alternative documented in the approval record.
- **Evidence:** User explicitly approved the M1 plan and D-003 on 2026-11-17. [`docs/agents/DECISIONS.md:32`](https://github.com/Fleseriu-Stefan/p28-companywatch/blob/c5c0b713c77e8298c6eb307d365454f356788022/docs/agents/DECISIONS.md#L32), commit `c5c0b71`.
- **Source:** user · confidence high

## D-005 · CompanyWatch requirements and dataset approval
- **Status:** approved
- **Date:** 2026-11-17
- **Rule:** Build an ETL + API + Dashboard project using a real public dataset with at least 100,000 rows and two real versions, idempotent ingestion, quality reports, SQL-computed diff, schema-change detection, documented API and interactive dashboard. ONRC is a candidate only until its source, schema and versions are verified. M1 implements technical foundations, not these dataset-dependent features.
- **Why:** Preserve the professor requirements supplied by the user without inventing dataset or interview evidence.
- **Rejected:** Treat ONRC as already approved before verifying its source, schema and editions.
- **Evidence:** User supplied the requirements and explicitly approved D-005 and M1 on 2026-11-17. [`docs/agents/DECISIONS.md:48`](https://github.com/Fleseriu-Stefan/p28-companywatch/blob/c5c0b713c77e8298c6eb307d365454f356788022/docs/agents/DECISIONS.md#L48), commit `c5c0b71`.
- **Source:** user · confidence high

## D-002 · Figma approval with versioned local design mocks
- **Status:** approved
- **Date:** 2026-11-06
- **Rule:** Create and visually approve designs in Figma. Preserve and version the approved representations in `docs/design/mocks/`. Implementation must follow the approved version, using its corresponding local mocks and documented tokens.
- **Why:** The project owner selected Figma for design creation and visual approval while retaining reviewable design representations in the repository.
- **Rejected:** No rejected alternative documented in the approval record.
- **Evidence:** User explicitly approved D-002 and the six-file documentation plan on 2026-11-06. [`docs/agents/DECISIONS.md:29`](https://github.com/Fleseriu-Stefan/p28-companywatch/blob/31004694038cefda9780cac4322992c39ce16e2f/docs/agents/DECISIONS.md#L29), commit `3100469`.
- **Source:** user · confidence high

## D-006 · Approved ONRC development sources
- **Status:** approved
- **Date:** 2026-11-17
- **Rule:** The official OD_FIRME.CSV editions dated 19.10.2026 and 04.11.2026 are approved for M2 development. Preserve source/resource identifiers, URLs, CC BY 4.0 attribution, transfer metadata and SHA-256. Complete source validation remains mandatory before publication. This implementation session may use synthetic fixtures and bounded source investigation only, not full ONRC downloads.
- **Why:** Two authentic editions were verified without claiming full-file integrity or complete quality.
- **Rejected:** No rejected alternative documented in the approval record.
- **Evidence:** User explicitly approved D-006 and the M2 build with these conditions. [`docs/agents/DECISIONS.md:68`](https://github.com/Fleseriu-Stefan/p28-companywatch/blob/b8a2b6f4e67ad50d6a9d3087c01f76820a50786b/docs/agents/DECISIONS.md#L68), commit `b8a2b6f`.
- **Source:** user · confidence high

## D-007 · ONRC parsing, candidate identity and minimal legal-entity scope
- **Status:** approved
- **Date:** 2026-11-17
- **Rule:** Use UTF-8 with BOM, separator ^ and literal quote characters as the candidate ONRC profile, validating the full file before publication. EUID is a candidate natural key; missing keys and all rows participating in duplicate keys must not be published automatically. Persist only reliably identified legal entities and minimal identifiers, name, legal form, county, locality and registration date. Detailed addresses and natural-person records are not retained. Unknown classifications fail closed and are reported. Temporary protected local raw files are permitted only during processing, excluded from Git and public output, and removed after processing including failures.
- **Why:** Sampling found malformed standard CSV quoting, duplicate/missing identifiers and natural-person records.
- **Rejected:** Automatically publish missing or duplicate EUIDs, or retain detailed addresses and natural-person records.
- **Evidence:** User explicitly approved D-007 and the M2 scope/data-minimization conditions; classification evidence is documented in ../ONRC-SOURCE.md. [`docs/agents/DECISIONS.md:76`](https://github.com/Fleseriu-Stefan/p28-companywatch/blob/b8a2b6f4e67ad50d6a9d3087c01f76820a50786b/docs/agents/DECISIONS.md#L76), commit `b8a2b6f`.
- **Source:** user · confidence high

## D-008 · ETL version lifecycle, SQL diff and atomic publication
- **Status:** approved
- **Date:** 2026-11-17
- **Rule:** Implement streaming download and SHA-256, strict parsing, validation, staging, reconciled quality reports, idempotent immutable versions, explicit manual approval and transactional atomic publication in MySQL. Compare published versions in SQL using EUID and NULL-safe field comparisons. Preserve existing MySQL data. Initially test only with synthetic fixtures and isolated MySQL databases. Evolve schema-dependent M1 tests as explicitly authorized, preserving baseline history and verifying upgrade data preservation. No commit, push, merge or deploy is authorized.
- **Why:** Incomplete or unapproved imports must not replace published data; M2 migrations supersede the test assumption that the database contains only the M1 baseline.
- **Rejected:** Replace published data with an incomplete or unapproved import.
- **Evidence:** User explicitly approved D-008, C-002 and the M2 implementation conditions, including evolution of M1 migration tests. [`docs/agents/DECISIONS.md:84`](https://github.com/Fleseriu-Stefan/p28-companywatch/blob/b8a2b6f4e67ad50d6a9d3087c01f76820a50786b/docs/agents/DECISIONS.md#L84), commit `b8a2b6f`.
- **Source:** user · confidence high

## D-009 · Mandatory final project scope
- **Status:** approved
- **Date:** 2026-11-19
- **Rule:** Deliver the mandatory P28 and general university requirements in [the requirements matrix](../P28-REQUIREMENTS.md). Preserve and reuse M1, M2 and M2.1. Exclude multi-year financial analysis from additional sources, fiscal/TVA checks, automatic notifications and commercial accounting-software integration. Add another dataset only if necessary for a mandatory requirement and explicitly approved.
- **Why:** The project owner supplied the complete scope and chose to retain the baseline in D-005.
- **Rejected:** Multi-year financial analysis from additional sources, fiscal or TVA checks, automatic notifications and commercial accounting-software integration.
- **Evidence:** [Section C decision review and scope](../P28-REQUIREMENTS.md#section-c-decision-review). [`docs/agents/DECISIONS.md:99`](https://github.com/Fleseriu-Stefan/p28-companywatch/blob/f75435fa627fe573ec9169d951312d5a5e786b21/docs/agents/DECISIONS.md#L99), commit `f75435f`.
- **Source:** user · confidence high

## D-010 · Observed company history
- **Status:** approved
- **Date:** 2026-11-19
- **Rule:** Resolve the latest published edition dated on or before the requested date. Query by EUID using validity intervals and show the selected edition date and source. Return unavailable before the earliest eligible edition. If the company is absent, report its absence from the selected snapshot. Infer no exact real-world change date.
- **Why:** A dated export establishes an observed state and its source. Historical queries must exclude later observations.
- **Rejected:** Infer an exact real-world change date from the export editions.
- **Evidence:** Section C question 7 and explicit approval of this documentation package. See [historical acceptance](../P28-REQUIREMENTS.md#acceptance-for-the-main-workflow). [`docs/agents/DECISIONS.md:107`](https://github.com/Fleseriu-Stefan/p28-companywatch/blob/f75435fa627fe573ec9169d951312d5a5e786b21/docs/agents/DECISIONS.md#L107), commit `f75435f`.
- **Source:** user · confidence high

## D-011 · Application roles and access boundaries
- **Status:** approved
- **Date:** 2026-11-19
- **Rule:** Serve visitors through protected read-only routes for published data, history, comparisons and saved visualizations, without visitor accounts or API keys. Require valid API keys, rate limits and quotas for the external API. Share query logic across both route sets. Require authenticated, server-side authorization for privileged actions. Curators run and review ingestion, approve mappings and publish validated editions. Administrators manage users, roles, API keys and permissions. Curators cannot grant themselves privileges or manage administrator permissions.
- **Why:** The four roles need distinct access boundaries while public visitors must be able to use the dashboard without credentials.
- **Rejected:** Require visitor credentials for the public dashboard or allow curators to grant themselves privileges.
- **Evidence:** Section C questions 11 and 17 and explicit approval of this documentation package. [`docs/agents/DECISIONS.md:115`](https://github.com/Fleseriu-Stefan/p28-companywatch/blob/f75435fa627fe573ec9169d951312d5a5e786b21/docs/agents/DECISIONS.md#L115), commit `f75435f`.
- **Source:** user · confidence high

## D-013 · Schema review and publication
- **Status:** approved
- **Date:** 2026-11-19
- **Rule:** Record each version's source schema and explicit canonical mapping. Display detected differences, including old and new column names, and suggest only mappings supported by evidence. Curators explicitly resolve ambiguous required mappings, review or correct suggestions, and approve the mapping. Publication stays blocked until required mappings are resolved, validation succeeds and the curator approves publication under D-008. Earlier published versions stay immutable and queryable.
- **Why:** Schema changes must undergo explicit review and must preserve previously published data.
- **Rejected:** Automatically accept an ambiguous required mapping or publish before validation and curator approval.
- **Evidence:** Section C question 10 and explicit approval of this documentation package. [`docs/agents/DECISIONS.md:131`](https://github.com/Fleseriu-Stefan/p28-companywatch/blob/f75435fa627fe573ec9169d951312d5a5e786b21/docs/agents/DECISIONS.md#L131), commit `f75435f`.
- **Source:** user · confidence high

## D-014 · Grouped ONRC aggregates
- **Status:** approved
- **Date:** 2026-11-19
- **Rule:** COUNT company rows by published edition and legal form. SUM accepted and quarantined records separately by edition using one selected published report per edition. Report intentional exclusions separately. AVG the equally weighted per-edition rates `quarantined_records / source_records` for selected editions of the ONRC dataset. Missing counts remain unavailable. Omit missing inputs and zero denominators from AVG and return null when none qualify. Preserve measured zeroes. Use only verified fields and ETL metrics.
- **Why:** Existing company rows and quality reports supply meaningful aggregates without duplicate counts from idempotent runs.
- **Rejected:** Treat missing measurements as zero or include zero denominators in the average.
- **Evidence:** Section C question 6 and explicit approval of the resulting aggregate definitions. [`docs/agents/DECISIONS.md:139`](https://github.com/Fleseriu-Stefan/p28-companywatch/blob/f75435fa627fe573ec9169d951312d5a5e786b21/docs/agents/DECISIONS.md#L139), commit `f75435f`.
- **Source:** user · confidence high

## D-015 · Main dashboard and export semantics
- **Status:** approved
- **Date:** 2026-11-19
- **Rule:** Keep search by verified name or CUI, company selection, profile and edition comparison on the main page. Offer verified legal form, county and locality filters, plus edition and applicable change-type filters for comparisons. CSV and XLSX export all matching results using the active filters, sort, editions and view. Include identifier, change type, edition references and previous/current values for comparisons. Export grouped rows for aggregate views and identify unavailable values in both formats.
- **Why:** The main page supports the accountant's preliminary partner check. Both export formats must represent the same selected data across pagination.
- **Rejected:** Limit an export to the current page or use a different selection from the active view.
- **Evidence:** Section C questions 2–4 and 14–16 and explicit approval of this documentation package. See [main workflow acceptance](../P28-REQUIREMENTS.md#acceptance-for-the-main-workflow). [`docs/agents/DECISIONS.md:147`](https://github.com/Fleseriu-Stefan/p28-companywatch/blob/f75435fa627fe573ec9169d951312d5a5e786b21/docs/agents/DECISIONS.md#L147), commit `f75435f`.
- **Source:** user · confidence high

## D-016 · Docker verification on every push and on pull requests
- **Status:** approved
- **Date:** 2026-11-28
- **Rule:** Run GitHub Actions verification on every push and on pull requests. Run application verification in Docker with real MySQL integration tests. Use pytest and HTTPX for backend tests, Ruff for Python checks, and TypeScript and ESLint for frontend checks. CI checks the ledger, backend tests, frontend build and Compose smoke behaviour. Pin compatible dependencies during implementation.
- **Why:** Verify feature branch revisions before PR review and give the owner green CI evidence for merges.
- **Rejected:** Limit push-triggered verification to `main` as in D-004.
- **Evidence:** The project owner explicitly approved D-016 and its supersession of D-004. [Delivery approval and scope](../../AI_LOG.md#2026-11-28--delivery-mode-approval-and-ci). [`docs/agents/DECISIONS.md:149`](https://github.com/Fleseriu-Stefan/p28-companywatch/blob/bb14de297c95165efd2bb78e9fa05904a9f091aa/docs/agents/DECISIONS.md#L149), commit `bb14de2`.
- **Source:** user · confidence high

## D-017 · Temporary delivery authorization through December 3
- **Status:** approved
- **Date:** 2026-11-28
- **Rule:** Through the end of 2026-12-03 in Europe/Bucharest, the project owner pre-authorizes commits and pushes on feature branches, opening pull requests, merging after CI is green for the current PR revision, full download and ingestion of the two D-006 editions (19.10.2026 and 04.11.2026), and deployment to the Azure VM `companywatch-live`. Each delivery plan is size S or M and covers one unit. Multi-gate campaigns are out of scope. D-017 takes precedence over conflicting per-action authorization rules and the original D-006 and D-008 implementation restrictions during this window. Per-action authorization resumes on 2026-12-04. D-007 raw-data protections, existing database protections, full source validation, and explicit approval before publication continue to apply.
- **Why:** Focus work on the December 3 delivery and let approved delivery units proceed without repeated authorization for routine steps.
- **Rejected:** Continue the M2.3C pilot, gate, or synthetic benchmark campaign. Carry the standing authorization past the delivery deadline.
- **Evidence:** The project owner explicitly approved D-017, deferred Q-013 and Q-014, and subsequently replaced the Oracle deployment target with Azure. [Delivery approval](../../AI_LOG.md#2026-11-28--delivery-mode-approval-and-ci) · [Azure approval](../../AI_LOG.md#2026-11-28--minimal-azure-production-deployment). [`docs/agents/DECISIONS.md:160`](https://github.com/Fleseriu-Stefan/p28-companywatch/blob/328880d3ecef20c9876535ac2f57c4ff28e0d66b/docs/agents/DECISIONS.md#L160), commit `328880d`.
- **Source:** user · confidence high

## D-018 · Reproducible ONRC EUID subset
- **Status:** approved
- **Date:** 2026-11-28
- **Rule:** Fully parse and validate both D-006 editions. Calibrate in one streaming Python pass per raw file in protected tmpfs, with transient in-memory identity hashes and no MySQL staging. For each edition find the 120,000th smallest hash among valid legal-entity EUIDs occurring exactly once in the full source. Freeze one threshold at one above the larger of the two values. Hash the exact UTF-8 EUID with SHA-256 and select when its unsigned big-endian value is strictly below the threshold. Apply the rule before batching for staging. Keep all source occurrences of selected EUIDs for duplicate detection under D-007. Bind the calibration to both resource IDs and full checksums. Record the rule and threshold in each manifest and DATA.md. Report out-of-subset valid rows separately from invalid rows and distinguish full-source from subset duplicate counts. Require at least 110,000 accepted distinct EUIDs in each edition before manual publication.
- **Why:** Reduce staging volume and keep membership reproducible across editions, with a 10,000-record calibration margin above the required minimum.
- **Rejected:** County filter, because it biases geographic coverage and county changes could alter membership. First-N-rows, because it depends on source order and can split duplicate groups.
- **Evidence:** Project owner approved D-018, the C-002 amendment, and the two-step delivery. Real calibration follows separate owner approval after Step A merges. [`docs/agents/DECISIONS.md:170`](https://github.com/Fleseriu-Stefan/p28-companywatch/blob/6f2a26a0beff3a4747e2c5c11a3f6b0e30b6964d/docs/agents/DECISIONS.md#L170), commit `6f2a26a`.
- **Source:** user · confidence high

## D-020 · Draft 2 design for the main ONRC workflow
- **Status:** approved
- **Date:** 2026-11-28
- **Rule:** Apply D-002 using the owner-approved Draft 2 reference for DS-CW-registru (Start and Results) and DS-CW-istoric (observed history in the company profile). For these screens Draft 2 supersedes the Etapa D visual tokens, typography, navigation and motion rules. Keep the Draft 1 records and references for their original scope. The owner reviews and approves the Draft 2 screenshots and specific Figma frames before the revised Unit 1 implementation plan is submitted for approval.
- **Why:** The project owner selected a new visual reference before Unit 1 implementation and requested a unified company page with comparison and history.
- **Rejected:** Retain the Draft 1 visual rules for the screens explicitly moved to Draft 2.
- **Evidence:** Owner approval of the [Draft 2 reference](../design/reference/draft2/DRAFT2-SPEC.md), with [current design guidance](../design/DESIGN.md#draft-2--registrul-onrc--unitatea-1). D-010 and D-015 continue to define the data and workflow. [`docs/agents/DECISIONS.md:182`](https://github.com/Fleseriu-Stefan/p28-companywatch/blob/713d72445c1e0508900fd81262877b28de5c549c/docs/agents/DECISIONS.md#L182), commit `713d724`.
- **Source:** user · confidence high

## D-021 · Reproducible saved views
- **Status:** approved
- **Date:** 2026-11-29
- **Rule:** Authenticated curators and administrators can create and manage saved views. Visitors can open stable links without write permission. Use one `saved_views` table and `/v/{slug}` route, with a stored kind. Search views retain the query, active filters and sort. Analysis views retain filters and chart configuration when analysis saving is implemented. Store the exact published version or version pair required by the view and resolve the current publication at save time when a version is omitted. Keep links and versions available across restarts and later publications until authorized deletion.
- **Why:** Both a registry search and an analysis need to reproduce the same selection when opened from a shared link.
- **Rejected:** Resolve a saved link against a newer edition rather than its pinned edition.
- **Evidence:** D-012 and the project owner's approval of the Unit 2 plan and stored view kind on 2026-11-29. [`docs/agents/DECISIONS.md:182`](https://github.com/Fleseriu-Stefan/p28-companywatch/blob/4699af9ac98395001a9fb74780f704aa2cf4553b/docs/agents/DECISIONS.md#L182), commit `4699af9`.
- **Source:** user · confidence high

## D-022 · Private company visit history
- **Status:** approved
- **Date:** 2026-11-29
- **Rule:** Replace the shared sidebar's „Istoric observat” link with „Firme vizitate” at `/vizitate` for signed-in curators and administrators. The company profile includes observed history under D-010. Record an operator's resolved company profiles in `company_visits` with `user_id`, EUID and UTC `last_visited_at`. Keep the latest 50 distinct EUIDs per operator, newest first. An operator can view or clear only their own visits under C-004.
- **Visual review:** For this change, reuse the approved „Vizualizări salvate” directory layout and Draft 2 components. The project owner reviews the implementation screenshots at 360, 768 and 1440 px in light and dark themes. This change requires no new mock or Figma round under D-002.
- **Why:** Give operators a private shortcut back to companies they recently opened.
- **Rejected:** Keep the shared sidebar’s „Istoric observat” link or expose an operator’s visits to other users.
- **Evidence:** The project owner approved D-022, the C-004 amendment and the plan with this visual review adjustment on 2026-11-29. [`docs/agents/DECISIONS.md:191`](https://github.com/Fleseriu-Stefan/p28-companywatch/blob/d28692b8606c312796a4734d181c10ca8d0d3e7e/docs/agents/DECISIONS.md#L191), commit `d28692b`.
- **Source:** user · confidence high

## D-023 · Mobile navigation drawer
- **Status:** approved
- **Date:** 2026-11-30
- **Rule:** Amend the narrow-screen navigation in D-020. At the existing `860px` breakpoint and below, the shared sidebar is hidden by default. A three-line button before the logo opens the same navigation as an overlay. Close it from the button, a navigation link, an outside tap or Escape. Use `aria-label="Deschide meniul"` or `aria-label="Închide meniul"`, `aria-expanded` and `aria-controls`. Move focus into the drawer on open and restore it to the button on close. Above the breakpoint, keep the desktop sidebar and layout.
- **Why:** The stacked navigation pushed company search below the first screen.
- **Visual review:** Apply the owner's specification and verify the drawer against the existing Draft 2 tokens in Chromium at 360 and 768 px, light and dark. Compare at 1440 px with the pre-change application. The owner approved this review in place of a new Figma round under D-002.
- **Evidence:** Project owner approved the mobile navigation plan and Chromium review on 2026-11-30. [Design guidance](../design/DESIGN.md#draft-2--registrul-onrc--unitatea-1) · [AI catalog](../../AI_LOG.md#2026-11-30--meniul-de-navigare-pe-mobil).
- **Source:** user · confidence high
- **Confirmed:** 2026-11-30
