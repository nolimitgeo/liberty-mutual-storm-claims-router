# Prompt — 2026-12-13 — claim-cleaning pipeline

Joba's request, verbatim (plus: "Keep track of my prompts and decisions as well").

---

TASK: I want you to rebuild all 181 claim records from the attached sample into clean records using the instructions and findings below.

CLAIMS FINDINGS & ACTIONS

What we found in the assignment and review
• Intake labels are not a reliable stand-alone severity signal: some claims labeled "Minor Damage" have urgent or unlivable outcomes. Compare the label with the description and habitability evidence; flag the mismatch for review rather than automatically downgrading urgency.
• The review reported 13 occupancy conflicts. This count is not yet verified: check the source rows and underlying notes, confirm what each occupancy field means, and record the claim IDs and evidence before treating the number as confirmed. Occupancy status and habitability are different concepts.
• Observed wait times appeared similar across urgency groups. This is an observation about the reviewed data, not evidence of SLA targets or compliance. Verify the groups, date definitions, calculations and source rows, then compare to documented targets only if those targets are available.

Reusable cleaning checklist while going through the rows:

Preserve each raw address and source; suggest a normalized address only when supported, and flag material conflicts or uncertain matches. Do not invent a unit or choose between competing locations.

Correct only unambiguous text errors without changing meaning, quantities or negation; retain the original and mark uncertain wording for review

Return missing fields and conflicting values with their source; normalize only supported formats, leave unknowns unknown, and never infer a missing fact

Compare the label with cited descriptions; identify the mismatch and relevant safety evidence without silently replacing the label or making an unsupported severity decision.

Attribute each statement to its source and date where available; describe only evidence actually provided, note missing photos or notes, and flag conflicts without assuming one account is correct.

SOME COMMON RULES FOR CLEANING:

• Keep raw source values and cleaned/proposed values separately, linked to the claim ID, source document or row, and relevant evidence. Record the change, reason, uncertainty and review status so every decision can be traced.
• Normalize formatting when safe; do not fabricate facts, merge uncertain claims, erase contradictions or treat an intake label as ground truth. Use explicit flags for missing evidence, conflicting values and human review.
• Suggested output per claim: claim ID; original and cleaned values; source/evidence references; detected issues; suggested action; confidence or uncertainty; review status. A reviewer resolves material conflicts before a cleaned record is used for routing.

SOURCE AND TOOLS:
Use the Liberty Mutual Gulf Coast Hurricane Claims Sample with 181 claims as the source. Find the attached or local source file in the project and identify the exact path before processing. If the source is missing or multiple candidates are ambiguous, stop and ask me which file to use. Keep the original source unchanged. Read CSV or Excel files with Python using appropriate libraries; use Docling only if the input is an actual PDF.

BEFORE THE FULL RUN — APPROVAL GATE:
Select and show me 3 cleaned examples: one straightforward claim, one with missing data, and one with conflicting evidence. Include the original values, proposed cleaned values, source references and review flags. Then stop and wait for my explicit approval before processing all 181 claims or producing the full-run workbook. The IDs listed above are possible difficult examples, not a requirement to invent their contents or use them if they do not fit.

OUTPUT AFTER APPROVAL:
Create one new workbook at data/output/liberty_mutual_claims.xlsx; do not overwrite or modify the source. Include these tabs:
• Clean Claims: one row per claim ID, with original and cleaned values where applicable, source references, and a review status. Do not silently merge duplicate or missing IDs; report them for review.
• Review Queue: one row per unresolved issue, linked to the claim ID, with conflicting evidence and sources, the reason for review, and a priority. A claim may have multiple issues. When a conflict could change urgency, route it to priority human review rather than silently assigning it to a routine queue.

After the approved full run, report the output path, number of claim records produced, missing and duplicate IDs, and flagged claim IDs with their reasons and priorities. If the source count differs from 181, report the actual count and discrepancy; do not invent records.

GIT SAFETY AND HANDOFF:
Show me what files would be included in Git and suggest this commit message: Add claim-cleaning pipeline. Stop before committing or pushing; do not commit or push without my separate explicit approval. Keep the source claims and generated workbooks out of the public repository, and check what would be included before any proposed Git action.
