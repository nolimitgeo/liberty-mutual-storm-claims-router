# Liberty Mutual Storm Claims Router

Routes synthetic Gulf Coast hurricane claims (181 claims) into work queues.

## Phase one: cleaned claims (done)

The claims were cleaned in a **one-off review by Claude**. Claude read every claim against a cleaning checklist: keep raw values, normalize only what the source supports, leave unknowns unknown, never treat the intake label as ground truth, and flag conflicts instead of resolving them.

| File | What it is |
|---|---|
| `docs/prompts/2026-12-13-claims-cleaning.md` | The prompt given to Claude for the cleaning, verbatim. |
| `Liberty Mutual Gulf Coast Hurricane Claims Sample (181 claims).xlsx` | Source data (synthetic), unchanged. |
| `data/output/liberty_mutual_claims.xlsx` | **The cleaned output.** |
| `data/review/conflict_register.csv` | Claude's review notes: each conflict between the claim form, the claimant's description and the field photo notes, with exact quotes, a priority and a reason. |

### Workbook tabs

| Tab | Contents |
|---|---|
| **Standardized Claims** | All 181 claims: original and cleaned values side by side, evidence references, issues, and review status. |
| **Ready for Routing** | The 35 claims with no open issues. |
| **Review Queue** | 270 open issues, one row each, with the conflicting evidence, the reason and a priority. |
| **Findings Check** | Recount of the reported "13 occupancy conflicts" (not confirmed under either definition) and filing-to-inspection wait times by queue (an observation only; there are no SLA targets in the source). |

### Priorities

- **P1 — priority human review (43 claims).** A conflict that could change urgency or safety. For example, the form says the household is in the home but the photo notes say it is unsafe.
- **P2 — needs review.** Conflicting or missing information that doesn't affect urgency: shared policy numbers, possible duplicates, unknown occupancy, photo-note references shared across claims.
- **P3 — minor cleanup.** Address normalization and condo addresses with no unit number. No unit is ever invented.

## Phase two: the router (next)

A prompt that classifies each cleaned claim into a work queue. It works from the cleaned workbook, including each claim's open review flags, so that a claim with a P1 conflict goes to a human rather than to a routine queue.
