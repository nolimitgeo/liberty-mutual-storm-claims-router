# Storm Claims Router — claim-cleaning pipeline

Takes the synthetic Gulf Coast hurricane claims sample (181 claims) and turns it into a reviewable workbook. Every raw value is kept, cleaned values sit beside the originals, and every unresolved issue goes to a review queue with a priority. The pipeline does not decide severity or habitability itself. It only quotes the evidence that is already in the source.

## Requirements

- Python 3.14+
- [uv](https://docs.astral.sh/uv/)

## Setup

```bash
uv sync
```

## Run the tests

```bash
uv run pytest
```

The tests read the real source workbook and check that:
- the three approved example claims come out as expected,
- a claim labeled "Minor Damage" with unsafe photo notes is never downgraded,
- every quote in the conflict register appears word for word in the source,
- the source file is unchanged after a build,
- the workbook has the expected tabs, and Ready for Routing excludes any claim with an open issue.

## Run the pipeline

```bash
uv run python -m pipeline.clean_claims --full-run
```

`--full-run` is required, as a guard against regenerating the output by accident. The run prints the source row count, the number of claim records, any duplicate or missing claim IDs, and the number of review-queue rows.

The run **overwrites** `data/output/liberty_mutual_claims.xlsx`. It refuses to write over the source workbook.

## Inputs

| File | What it is |
|---|---|
| `Liberty Mutual Gulf Coast Hurricane Claims Sample (181 claims).xlsx` | Source data (synthetic). Sheet `Data`, one row per claim. Never modified. |
| `data/review/conflict_register.csv` | Conflicts between sources (form vs. claimant description vs. field photo notes), found by a manual read of all 181 rows. Each entry quotes both sides verbatim, with a priority and a reason. The pipeline fails if the register cites a claim ID that isn't in the source. |

## Output: `data/output/liberty_mutual_claims.xlsx`

| Tab | Contents |
|---|---|
| **Standardized Claims** | All claims, one row each: original values (`orig_*`), cleaned values (`cleaned_*`), source row reference, evidence references, shared photo/policy refs, issues, highest priority, confidence, and review status. |
| **Ready for Routing** | Only claims with no open issues. Claims whose only issues are P3 are left out until a reviewer confirms them. |
| **Review Queue** | One row per unresolved issue: claim ID, issue type, priority, the two conflicting pieces of evidence with their fields, the reason, the suggested action, and who identified it. |
| **Findings Check** | Recount of the reported "13 occupancy conflicts" under two definitions, plus filing-to-inspection wait times by handler queue (an observation only; the source has no SLA targets). |

### Priorities

- **P1 — priority human review.** A conflict that could change urgency or safety: for example, the form says the household is in the home but the photo notes say it is unsafe, or the claimant describes structural loss but the notes say the house is intact.
- **P2 — needs review.** Conflicting or missing information that doesn't affect urgency: shared policy numbers, possible duplicates, unknown occupancy, shared photo-note references.
- **P3 — minor cleanup.** Address normalization (e.g. "Lk" → "Lake") and condo addresses with no unit number. No unit is ever invented.

A shared photo-note reference (the same `FPN-` ref cited by several claims with different notes) is P2. It is raised to P1 only when the claim's urgent conflict depends on those notes, and the row records why.

## Cleaning rules

- Raw values are never overwritten. Cleaned values sit in separate columns.
- Only supported normalizations are applied. Unknowns stay unknown.
- Intake labels and handler queues are never changed. Mismatches are flagged instead.
- Possible duplicates are reported, never merged.
- Claimant and adjuster wording is kept as written. Unclear wording is flagged rather than corrected.
