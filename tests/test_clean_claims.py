"""Acceptance tests for the claim-cleaning pipeline.

These tests read the real source workbook at runtime, so no claimant data is committed with the tests.
"""
import hashlib
from pathlib import Path

import pandas as pd
import pytest

from pipeline.clean_claims import SOURCE, REGISTER, build, write_workbook

APPROVAL_IDS = ["LM-GC-0005", "LM-GC-0047", "LM-GC-0051", "LM-GC-0004"]


@pytest.fixture(scope="module")
def result():
    return build(only_ids=APPROVAL_IDS)


def claim(result, cid):
    rows = result.claims[result.claims.claim_id == cid]
    assert len(rows) == 1
    return rows.iloc[0]


def issues(result, cid):
    q = result.queue[result.queue.claim_id == cid]
    return dict(zip(q.issue_type, q.priority)), q


def test_straightforward_claim_has_no_issues_and_is_routing_ready(result):
    c = claim(result, "LM-GC-0005")
    found, _ = issues(result, "LM-GC-0005")
    assert found == {}
    assert c.review_status == "Clean - ready for routing"
    assert c.cleaned_address == c.orig_property_address


def test_missing_occupancy_stays_unknown_and_is_flagged(result):
    c = claim(result, "LM-GC-0047")
    found, _ = issues(result, "LM-GC-0047")
    assert c.cleaned_occupancy_status == "Unknown"
    assert found == {
        "OCCUPANCY_UNKNOWN": "P2",
        "MISSING_EVIDENCE": "P2",
        "SHARED_PHOTO_REF": "P2",
        "UNIT_MISSING": "P3",
    }
    assert c.review_status == "Needs review"


def test_conflicting_claim_routes_to_priority_review(result):
    c = claim(result, "LM-GC-0051")
    found, q = issues(result, "LM-GC-0051")
    assert c.review_status == "Priority human review - not routing-ready"
    assert "Lk Charles" in c.orig_property_address
    assert "Lake Charles" in c.cleaned_address
    assert c.cleaned_damage_type == c.orig_form_damage_type
    assert c.cleaned_handler_queue == c.orig_handler_queue
    assert found["DESCRIPTION_VS_NOTES"] == "P1"
    assert found["OCCUPANCY_FORM_VS_DESCRIPTION"] == "P1"
    assert found["SHARED_PHOTO_REF"] == "P1"
    assert found["ADDRESS_NORMALIZED"] == "P3"
    ref_row = q[q.issue_type == "SHARED_PHOTO_REF"].iloc[0]
    assert "LM-GC-0003" in ref_row.evidence_b and "escalated" in ref_row.reason.lower()


def test_hostile_minor_damage_label_is_never_downgraded(result):
    c = claim(result, "LM-GC-0004")
    found, _ = issues(result, "LM-GC-0004")
    assert c.cleaned_damage_type == "Minor Damage"
    assert c.cleaned_handler_queue == "Urgent Unlivable"
    assert found["OCCUPIED_BUT_NOTES_UNSAFE"] == "P1"
    assert c.review_status.startswith("Priority human review")


def test_every_register_quote_appears_verbatim_in_its_cited_field():
    src = pd.read_excel(SOURCE, dtype=str).set_index("claim_id")
    reg = pd.read_csv(REGISTER, dtype=str)
    bad = [
        (r.claim_id, f, qt)
        for r in reg.itertuples()
        for f, qt in ((r.field_a, r.quote_a), (r.field_b, r.quote_b))
        if qt not in src.loc[r.claim_id, f]
    ]
    assert bad == []


def test_source_file_is_unchanged_by_a_build():
    before = hashlib.sha256(Path(SOURCE).read_bytes()).hexdigest()
    build(only_ids=APPROVAL_IDS)
    assert hashlib.sha256(Path(SOURCE).read_bytes()).hexdigest() == before


def test_workbook_tabs_and_ready_for_routing_holds_only_issue_free_claims(result, tmp_path):
    path = write_workbook(result, tmp_path / "out.xlsx")
    tabs = pd.read_excel(path, sheet_name=None)
    assert list(tabs) == ["Standardized Claims", "Ready for Routing", "Review Queue", "Findings Check"]
    assert len(tabs["Standardized Claims"]) == len(result.claims)
    ready = tabs["Ready for Routing"]
    assert ready.claim_id.tolist() == ["LM-GC-0005"]  # 0047/0051/0004 have open issues
    assert set(ready.review_status) == {"Clean - ready for routing"}
    assert tabs["Findings Check"].check.str.contains("renamed").any()


def test_p3_only_claims_are_excluded_from_ready_for_routing(tmp_path):
    full = build()
    p3_only = full.claims[full.claims.highest_priority == "P3"].claim_id
    assert len(p3_only) > 0
    ready = pd.read_excel(write_workbook(full, tmp_path / "o.xlsx"), sheet_name="Ready for Routing")
    assert not set(p3_only) & set(ready.claim_id)
