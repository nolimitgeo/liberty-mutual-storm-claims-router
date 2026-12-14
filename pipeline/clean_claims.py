"""Claim-cleaning pipeline (phase one).

Keeps raw source values, adds only supported normalizations, and routes every unresolved
issue to a Review Queue. It does not infer severity or habitability: conflicts between
sources come from the human-curated conflict register (quotes verified against the source).
"""
from __future__ import annotations

import logging
import re
import sys
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

log = logging.getLogger("clean_claims")

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "Liberty Mutual Gulf Coast Hurricane Claims Sample (181 claims).xlsx"
REGISTER = ROOT / "data" / "review" / "conflict_register.csv"
OUTPUT = ROOT / "data" / "output" / "liberty_mutual_claims.xlsx"
EXPECTED_COUNT = 181
PRIORITY_RANK = {"P1": 1, "P2": 2, "P3": 3}
QUEUE_COLS = ["claim_id", "issue_type", "priority", "field_a", "evidence_a",
              "field_b", "evidence_b", "reason", "suggested_action", "source_ref", "identified_by"]


@dataclass
class Result:
    claims: pd.DataFrame
    queue: pd.DataFrame
    findings: pd.DataFrame
    source_count: int
    duplicate_ids: list[str]
    missing_ids: list[str]


def _issue(cid, itype, prio, fa, ea, fb, eb, reason, action, src, by="pipeline structural check"):
    return dict(zip(QUEUE_COLS, [cid, itype, prio, fa, ea, fb, eb, reason, action, src, by]))


def _normalize_address(addr: str, county: str) -> tuple[str, str]:
    """Expand 'Lk Charles' only where the parish supports it. Returns (cleaned, reason)."""
    if " Lk Charles," in addr and county == "Calcasieu Parish":
        return addr.replace(" Lk Charles,", " Lake Charles,"), "Expanded 'Lk' to 'Lake' (Calcasieu Parish supports Lake Charles)"
    return addr, ""


def build(only_ids: list[str] | None = None) -> Result:
    src = pd.read_excel(SOURCE, sheet_name="Data", dtype=str)
    src["source_row"] = src.index + 2  # Excel row (header is row 1)
    source_count = len(src)
    if source_count != EXPECTED_COUNT:
        log.warning("Source has %d rows, expected %d", source_count, EXPECTED_COUNT)

    ids = src.claim_id
    duplicate_ids = sorted(ids[ids.duplicated(keep=False)].unique())
    nums = sorted(int(m.group(1)) for x in ids if (m := re.fullmatch(r"LM-GC-(\d{4})", str(x))))
    missing_ids = [f"LM-GC-{n:04d}" for n in range(1, max(nums) + 1) if n not in set(nums)]

    def group(col):
        return src.groupby(col).claim_id.apply(list).to_dict()

    by_ref, by_pol, by_addr = group("photo_notes_ref"), group("policy_number"), group("property_address")
    by_dup = src.groupby(["estimated_loss", "date_filed", "inspection_date"]).claim_id.apply(list).to_dict()

    register = pd.read_csv(REGISTER, dtype=str)
    unknown = set(register.claim_id) - set(ids)
    if unknown:
        raise ValueError(f"Register cites claim IDs not in source: {sorted(unknown)}")

    rows = src if only_ids is None else src[src.claim_id.isin(only_ids)]
    claims, queue = [], []
    for r in rows.itertuples(index=False):
        cid, ref = r.claim_id, f"{SOURCE.name} | Data!row {r.source_row}"
        issues = []
        for g in register[register.claim_id == cid].itertuples():
            issues.append(_issue(cid, g.issue_type, g.priority, g.field_a, g.quote_a, g.field_b, g.quote_b,
                                 g.reason, g.suggested_action, ref, "conflict register (manual read, verified quotes)"))

        cleaned_addr, addr_reason = _normalize_address(r.property_address, r.county)
        if addr_reason:
            issues.append(_issue(cid, "ADDRESS_NORMALIZED", "P3", "property_address", r.property_address,
                                 "cleaned_address", cleaned_addr, addr_reason, "Reviewer confirms normalization.", ref))
        if r.property_type == "Condo Unit" and not re.search(r"\b(Unit|Apt|#)\s*\w+", r.property_address):
            issues.append(_issue(cid, "UNIT_MISSING", "P3", "property_type", r.property_type, "property_address",
                                 r.property_address, "Condo address has no unit designator; none invented.",
                                 "Obtain unit number from policy records.", ref))
        if r.form_occupancy_status == "Unknown":
            issues.append(_issue(cid, "OCCUPANCY_UNKNOWN", "P2", "form_occupancy_status", "Unknown", "", "",
                                 "Occupancy not reported; left unknown, not inferred.", "Confirm occupancy with policyholder.", ref))
        for col, itype, why in (("policy_number", "SHARED_POLICY", "Policy number appears on other claims; not merged."),
                                ("property_address", "SHARED_ADDRESS", "Same address on another claim; not merged.")):
            others = [o for o in (by_pol if col == "policy_number" else by_addr)[getattr(r, col)] if o != cid]
            if others:
                issues.append(_issue(cid, itype, "P2", col, getattr(r, col), "other claims", ", ".join(others), why,
                                     "Reviewer checks whether these are separate losses, a duplicate, or a data-entry error.", ref))
        dup = [o for o in by_dup[(r.estimated_loss, r.date_filed, r.inspection_date)] if o != cid]
        if dup:
            issues.append(_issue(cid, "POSSIBLE_DUPLICATE", "P2", "estimated_loss+date_filed+inspection_date",
                                 f"{r.estimated_loss} / {r.date_filed} / {r.inspection_date}", "other claims", ", ".join(dup),
                                 "Identical loss amount and dates on another claim; not merged.", "Reviewer checks for a duplicate filing.", ref))

        shared = [o for o in by_ref[r.photo_notes_ref] if o != cid]
        if shared:
            # Escalate only when a P1 conflict for this claim depends on the photo notes.
            p1_on_notes = [i for i in issues if i["priority"] == "P1" and "field_photo_notes" in (i["field_a"], i["field_b"])]
            if p1_on_notes:
                prio = "P1"
                reason = ("Photo ref is also cited by other claims with different notes. Escalated to P1: this claim's "
                          f"{', '.join(sorted({i['issue_type'] for i in p1_on_notes}))} conflict relies on these notes, so "
                          "confirming which property they show could change whether urgent safety/habitability review is needed.")
            else:
                prio = "P2"
                reason = ("Photo ref is also cited by other claims with different notes. Kept at P2: no urgent "
                          "safety/habitability conflict for this claim depends on these notes.")
            issues.append(_issue(cid, "SHARED_PHOTO_REF", prio, "photo_notes_ref", r.photo_notes_ref, "other claims",
                                 ", ".join(shared), reason, "Confirm the photo set belongs to this property.", ref))

        top = min((PRIORITY_RANK[i["priority"]] for i in issues), default=None)
        status = {None: "Clean - ready for routing", 1: "Priority human review - not routing-ready",
                  2: "Needs review", 3: "Ready for routing - P3 cleanup pending confirmation"}[top]
        queue.extend(issues)
        claims.append({
            "claim_id": cid, "source_ref": ref,
            **{f"orig_{c}": getattr(r, c) for c in src.columns if c not in ("claim_id", "source_row")},
            "cleaned_address": cleaned_addr, "address_change_reason": addr_reason,
            "cleaned_damage_type": r.form_damage_type, "cleaned_occupancy_status": r.form_occupancy_status,
            "cleaned_handler_queue": r.handler_queue,
            "wait_days_filed_to_inspection": (pd.Timestamp(r.inspection_date) - pd.Timestamp(r.date_filed)).days,
            "evidence_refs": (f"form_damage_description (filed {r.date_filed}); field_photo_notes "
                              f"{r.photo_notes_ref} (inspected {r.inspection_date})"),
            "photos_in_source": "No - field photo notes only",
            "photo_ref_shared_with": ", ".join(shared),
            "issue_count": len(issues), "issues": "; ".join(f"{i['issue_type']} ({i['priority']})" for i in issues),
            "highest_priority": {1: "P1", 2: "P2", 3: "P3"}.get(top, ""),
            "confidence": {None: "High", 1: "Low - unresolved conflict", 2: "Medium", 3: "High"}[top],
            "review_status": status,
        })

    claims_df = pd.DataFrame(claims)
    queue_df = pd.DataFrame(queue, columns=QUEUE_COLS)
    if not queue_df.empty:
        queue_df = queue_df.sort_values(["priority", "claim_id"], kind="stable").reset_index(drop=True)
    return Result(claims_df, queue_df, _findings(src, register), source_count, duplicate_ids, missing_ids)


def _findings(src: pd.DataFrame, register: pd.DataFrame) -> pd.DataFrame:
    occ_types = {"OCCUPANCY_FORM_VS_DESCRIPTION": "Form occupancy vs claimant description (true occupancy conflict)",
                 "OCCUPIED_BUT_NOTES_UNSAFE": "Occupied/unknown per form vs photo notes say unsafe (habitability, not occupancy)"}
    out = [{"check": "Reported '13 occupancy conflicts'", "definition": d,
            "count": int((register.issue_type == t).sum()),
            "claim_ids": ", ".join(register[register.issue_type == t].claim_id),
            "note": "Count not equal to 13 under either definition; the review's definition is unknown."}
           for t, d in occ_types.items()]
    wait = (pd.to_datetime(src.inspection_date) - pd.to_datetime(src.date_filed)).dt.days
    for q, w in wait.groupby(src.handler_queue):
        out.append({"check": f"Wait time: handler_queue = {q}", "definition": "inspection_date - date_filed, calendar days",
                    "count": len(w), "claim_ids": "",
                    "note": f"median {w.median():.0f}, mean {w.mean():.1f}, min {w.min()}, max {w.max()}. "
                            "Observation only: no SLA targets in source."})
    return pd.DataFrame(out)


def write_workbook(res: Result, path: Path = OUTPUT) -> Path:
    if path.resolve() == SOURCE.resolve():
        raise ValueError("Refusing to overwrite the source workbook")
    path.parent.mkdir(parents=True, exist_ok=True)
    # Only claims with no open issues at any priority; P3-only claims wait for reviewer confirmation.
    ready = res.claims[res.claims.review_status == "Clean - ready for routing"]
    note = pd.DataFrame([{
        "check": "Tab naming: 'Clean Claims' renamed to 'Standardized Claims'",
        "definition": "Standardized Claims = all claims, original + cleaned values. "
                      "Ready for Routing = claims with no open Review Queue issues (P3-only claims excluded).",
        "count": len(ready), "claim_ids": "",
        "note": "Renamed at reviewer request (2026-12-13) so the tab name does not imply every claim is routable.",
    }])
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        res.claims.to_excel(xw, sheet_name="Standardized Claims", index=False)
        ready.to_excel(xw, sheet_name="Ready for Routing", index=False)
        res.queue.to_excel(xw, sheet_name="Review Queue", index=False)
        pd.concat([note, res.findings], ignore_index=True).to_excel(xw, sheet_name="Findings Check", index=False)
    return path


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    if "--full-run" not in sys.argv:
        sys.exit("Full run requires explicit approval: pass --full-run")
    res = build()
    out = write_workbook(res)
    print(f"wrote {out} | source rows {res.source_count} | claim records {len(res.claims)} | "
          f"duplicate ids {res.duplicate_ids} | missing ids {res.missing_ids} | queue rows {len(res.queue)}")
