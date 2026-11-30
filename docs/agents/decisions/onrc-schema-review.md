# ONRC schema review

## D-019 · Later official ONRC editions and schema review
- **Status:** approved
- **Date:** 2026-11-28
- **Rule:** Stage later official ONRC OD_FIRME editions from data.gov.ro. For manual intake the operator verifies the publisher, edition, license and package/resource IDs in the official catalog before supplying them to the ETL CLI. Preserve the D-006 checksums and D-018 calibration evidence for the two original editions. For later editions apply the same frozen EUID threshold and 110,000-row publication minimum, validate the full source and use protected temporary raw storage. Changed schemas require curator mapping approval and full revalidation under D-013. Final report approval and publication are manual. The daily catalog check is a separate delivery.
- **Why:** Later editions need reviewable mappings and a comparable subset before publication.
- **Rejected:** Bundle the daily catalog check into the schema-review delivery.
- **Evidence:** The project owner approved the add-decision proposal and split schema review from scheduled discovery. [`docs/agents/decisions/onrc-schema-review.md:8`](https://github.com/Fleseriu-Stefan/p28-companywatch/blob/e0eea80b6b85f4fd4012ed1644eec8189c8b96c8/docs/agents/decisions/onrc-schema-review.md#L8), commit `e0eea80`.
- **Source:** user · confidence high
