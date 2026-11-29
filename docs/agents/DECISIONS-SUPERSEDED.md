# Decisions superseded — p28-companywatch

<!-- graffino-agentic:begin v1 -->
> Decisions that no longer apply. **Never obeyed**; read only to explain old code or a
> past choice. Each points to the entry that replaced it. `ledger-lint.py --fix`
> keeps this file in sync: superseded entries move here from `DECISIONS.md`, and
> their index lines move here from its index.
<!-- graffino-agentic:end -->

## Index
- D-004 · Docker verification and continuous integration · _superseded-by D-016_
- D-012 · Reproducible saved visualizations · _superseded-by D-021_

---

## D-004 · Docker verification and continuous integration
- **Status:** superseded-by D-016
- **Date:** 2026-11-17
- **Rule:** Run application verification in Docker, with real MySQL integration tests. Use pytest and HTTPX for backend tests, Ruff for Python checks, TypeScript and ESLint for frontend checks, and GitHub Actions on pull requests and pushes to main. CI checks the ledger, backend tests, frontend build and Compose smoke behaviour. Pin compatible dependencies during implementation.
- **Why:** Make M1 startup and verification reproducible locally and in CI.
- **Evidence:** User explicitly approved the M1 plan and D-004 on 2026-11-17.

## D-012 · Reproducible saved visualizations
- **Status:** superseded-by D-021
- **Date:** 2026-11-19
- **Rule:** Authenticated curators and administrators can create and manage saved visualizations. Visitors can open stable links without write permission. Store filters, chart configuration and the exact published version or version pair. Resolve the latest published version at save time if none was selected. Keep the links and selected versions available after restarts and new publications until authorized deletion.
- **Why:** A shared visualization should keep displaying the data selection it was created with.
- **Evidence:** Section C questions 12 and 13 and explicit approval of this documentation package.
