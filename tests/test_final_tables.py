"""findings.csv, agreement.csv, agreement-summary.csv and proposals.csv of the
final export (#295, #296, #297)."""

from __future__ import annotations

import csv
import io
import json
import zipfile
from typing import Any

import ontospan
import pytest
from test_consolidation_origins import resolve_and_add, submitted
from test_consolidation_resolve_api import FIRST, SECOND, STATUS, build_round
from test_draft_sourced_inputs import client as client
from test_draft_sourced_inputs import env as env
from work_plan_support import BASE, doc, preflight, select_final

from ontotator.exchange.final_tables import (
    COUNT_COLUMNS,
    F1_COLUMNS,
    AgreementPair,
    ExportedUnit,
    Proposal,
    SubmissionFacts,
    agreement_summary,
    build_agreement_csv,
    build_proposals_csv,
    finding_origin,
)
from ontotator.exchange.proposal_checks import tool_chances


def rows(data: bytes) -> list[dict[str, str]]:
    assert data.startswith(b"\xef\xbb\xbf")
    return list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline="")))


def all_pairs_summary(archive: zipfile.ZipFile) -> dict[str, dict[str, str]]:
    """The agreement-summary.csv rows of every pair (``modes`` "all"), by scope."""
    return {
        r["scope"]: r
        for r in rows(archive.read("agreement-summary.csv"))
        if r["modes"] == "all"
    }


def final_archive(env: Any, request_id: str) -> zipfile.ZipFile:
    state = preflight(env)
    queued = env.lead.post(
        f"{BASE}/exports/final",
        json={
            "request_id": request_id,
            "state_digest": state["state_digest"],
            "acknowledged_warnings": [
                {"id": w["id"], "cause_revision": w["cause_revision"]}
                for w in state["warnings"]
            ],
            "accepted_omissions": state["omissions"],
        },
    )
    assert queued.status_code == 200, queued.text
    job_id = queued.json()["job_id"]
    jobs = env.app.state.jobs
    result = jobs.run(jobs.claim(job_id, "tables-test"), "tables-test")
    assert result.status == "succeeded", result.error
    downloaded = env.lead.get(f"/api/v1/jobs/{job_id}/download")
    assert downloaded.status_code == 200, downloaded.text
    return zipfile.ZipFile(io.BytesIO(downloaded.content))


@pytest.fixture
def consolidated(tmp_path):
    ns = build_round(tmp_path)
    ids = resolve_and_add(ns)
    sid = submitted(ns)["submission_id"]
    select_final(ns.env, doc("c1", "en"), sid)
    return ns, ids, sid, final_archive(ns.env, "tables-1")


def test_findings_have_one_row_per_finding_with_origin_and_passages(consolidated):
    _ns, ids, sid, archive = consolidated
    table = rows(archive.read("findings.csv"))
    columns = list(table[0])
    assert columns[:3] == ["row_type", "case_id", "language"]
    assert {"value_assertion", "value_temporality", "term_label"} <= set(columns)
    assert columns[-2:] == ["mentions", "covered_text"]
    by_submission: dict[str, list[dict[str, str]]] = {}
    for row in table:
        by_submission.setdefault(row["submission_id"], []).append(row)
    assert set(by_submission) == {sid, FIRST, SECOND}
    assert {r["row_type"] for r in by_submission[sid]} == {"selected"}
    assert {r["row_type"] for r in by_submission[FIRST]} == {"provenance"}
    origins = {r["annotation_id"]: r["origin"] for r in by_submission[sid]}
    assert origins == {
        ids["auto"]: "matched",
        ids["choose"]: "decided",
        ids["keep"]: "decided",
        ids["added"]: "added",
    }
    assert {r["origin"] for r in by_submission[FIRST]} == {"scratch"}
    a3 = next(r for r in by_submission[FIRST] if r["annotation_id"] == "a3")
    assert (a3["term_label"], a3["value_temporality"], a3["covered_text"]) == (
        "Hypotonia",
        "historical",
        "schwere",
    )
    start, end = (int(n) for n in a3["mentions"].split("-"))
    text = json.loads(archive.read("source-texts.jsonl").splitlines()[0])
    assert text["document"]["text"][start:end] == "schwere"
    assert a3["source_text_line"] == "1"
    # Each row names the bundle entry that holds its finding.
    with zipfile.ZipFile(io.BytesIO(archive.read(a3["archive_file"]))) as bundle:
        unit = json.loads(bundle.read(a3["bundle_entry"]))
    assert "a3" in {a["annotation_id"] for a in unit["annotation_set"]["annotations"]}


def test_agreement_compares_the_two_annotations_behind_the_result(consolidated):
    _ns, _ids, sid, archive = consolidated
    [pair] = rows(archive.read("agreement.csv"))
    assert {pair["submission_a"], pair["submission_b"]} == {FIRST, SECOND}
    assert sid not in pair.values()
    # a1/b1 equal; a2/b2 another term on overlapping text; a3/b3 other values;
    # b4 only in the second annotation.
    assert (
        pair["findings_a"],
        pair["findings_b"],
        pair["equal"],
        pair["compatible"],
        pair["term_conflicts"],
        pair["axis_conflicts"],
    ) == ("3", "4", "1", "0", "1", "1")
    assert pair["a_only"] == "0" and pair["b_only"] == "1"
    # Status epilepticus and Dialeptic seizure are siblings, not related (#303).
    assert pair["related_term_conflicts"] == "0"
    # So nothing is credited and the hierarchical value is the tolerant one (#600).
    assert pair["hierarchy_credited"] == "0"
    assert pair["annotation_hierarchical_f1"] == pair["annotation_tolerant_f1"]
    assert pair["annotation_strict_f1"] == f"{2 / 7:.4f}"
    summary = all_pairs_summary(archive)
    assert set(summary) == {"macro_mean", "pooled"}
    assert summary["pooled"]["texts"] == summary["pooled"]["pairs"] == "1"
    assert summary["pooled"]["annotation_strict_f1"] == f"{2 / 7:.4f}"
    assert summary["macro_mean"]["equal"] == ""


def test_archive_lists_and_hashes_the_tables(consolidated):
    _ns, _ids, _sid, archive = consolidated
    receipt = json.loads(archive.read("receipt.json"))
    tables = {"findings.csv", "agreement.csv", "agreement-summary.csv", "proposals.csv"}
    assert tables <= set(receipt["files"])
    readme = archive.read("README.txt").decode()
    assert all(name in readme for name in tables)
    assert "no kappa" in readme
    # The empty count cells of macro_mean are explained, not a gap.
    assert "count columns are empty on purpose" in " ".join(readme.split())
    # No proposal checks, so no person rows. The imported set of c1 names
    # test-tool and holds no finding: the tool ran there and proposed
    # nothing, so c1 counts for its recall with every final finding missed.
    [source] = rows(archive.read("proposals.csv"))
    assert (source["row_type"], source["tool"], source["tool_version"]) == (
        "source",
        "test-tool",
        "1",
    )
    assert (source["texts"], source["proposals"], source["matched"]) == ("1", "0", "0")
    assert int(source["final_findings"]) > 0
    assert (source["precision"], source["recall"]) == ("", "0.0000")


def test_proposals_count_decisions_per_tool_and_person_and_match_the_result(
    tmp_path,
):
    from proposal_check_support import proposal_env
    from test_proposal_check_export import _proposal_check

    env = proposal_env(tmp_path)
    selected = _proposal_check(env, "anno", ["confirmed", "rejected", "uncertain"])
    other = _proposal_check(env, "anno2", ["confirmed", "confirmed", "confirmed"])
    select_final(env, env.c1, selected)
    archive = final_archive(env, "tables-p")
    index = {r["submission_id"]: r for r in rows(archive.read("index.csv"))}
    first, second = index[selected]["author"], index[other]["author"]
    # The second check was not selected: it is in the archive for comparison.
    assert (index[other]["row_type"], index[other]["archive_file"]) == (
        "compared",
        "compared-results.ontospan.zip",
    )

    table = rows(archive.read("proposals.csv"))
    people = {r["pseudonym"]: r for r in table if r["row_type"] == "annotator"}
    assert set(people) == {first, second}
    assert {(r["tool"], r["tool_version"]) for r in table} == {("test-tool", "1")}
    counted = ("submissions", "proposals", "confirmed", "rejected", "changed")
    assert [people[first][k] for k in (*counted, "uncertain", "added")] == [
        "1", "3", "1", "1", "0", "1", "0",
    ]  # fmt: skip
    assert people[second]["confirmed"] == "3"
    assert people[first]["precision"] == ""
    [source] = [r for r in table if r["row_type"] == "source"]
    assert source["pseudonym"] == ""
    # Three proposals; the final result holds the one confirmed (the uncertain
    # proposal is no finding), which matches its proposal.
    assert (
        source["texts"],
        source["proposals"],
        source["final_findings"],
        source["matched"],
        source["precision"],
        source["recall"],
    ) == ("1", "3", "1", "1", "0.3333", "1.0000")

    findings = rows(archive.read("findings.csv"))
    mine = {r["origin"]: r for r in findings if r["submission_id"] == selected}
    assert set(mine) == {"confirmed", "uncertain"}
    assert mine["uncertain"]["unresolved"] == "yes"
    assert mine["confirmed"]["unresolved"] == ""
    assert mine["confirmed"]["submission_kind"] == "proposal_check"
    assert {
        (r["row_type"], r["origin"]) for r in findings if r["submission_id"] == other
    } == {("compared", "confirmed")}
    # The uncertain proposal is no finding of the person: 1 against 3.
    [pair] = rows(archive.read("agreement.csv"))
    assert {pair["findings_a"], pair["findings_b"]} == {"1", "3"}
    assert pair["equal"] == "1"
    assert pair["annotation_strict_f1"] == "0.5000"


def test_recall_counts_a_tool_that_proposed_nothing_on_a_text(tmp_path):
    """A second tool of c1's imported set proposes nothing there: it had the
    chance, so c1 counts for its recall, every final finding a miss."""
    from proposal_check_support import proposal_env
    from test_proposal_check_export import _proposal_check

    silent = {
        "actor_id": "quiet",
        "kind": "tool",
        "name": "quiet-tool",
        "version": "0.1",
    }
    env = proposal_env(tmp_path, extra_tools=(silent,))
    selected = _proposal_check(env, "anno", ["confirmed", "rejected", "uncertain"])
    select_final(env, env.c1, selected)
    archive = final_archive(env, "tables-silent")

    sources = {
        (r["tool"], r["tool_version"]): r
        for r in rows(archive.read("proposals.csv"))
        if r["row_type"] == "source"
    }
    assert set(sources) == {("test-tool", "1"), ("quiet-tool", "0.1")}
    measured = ("texts", "proposals", "final_findings", "matched")
    assert [sources[("test-tool", "1")][k] for k in (*measured, "recall")] == [
        "1", "3", "1", "1", "1.0000",
    ]  # fmt: skip
    quiet = sources[("quiet-tool", "0.1")]
    assert [quiet[k] for k in (*measured, "precision", "recall")] == [
        "1", "0", "1", "0", "", "0.0000",
    ]  # fmt: skip
    # It decided nothing, so no person counts a proposal of it.
    assert all(
        r["tool"] != "quiet-tool"
        for r in rows(archive.read("proposals.csv"))
        if r["row_type"] == "annotator"
    )


def test_agreement_covers_consolidated_and_directly_accepted_texts(tmp_path):
    """c1 is consolidated from two annotations; c2 is accepted directly from
    one of two. Both texts are compared, and the summary counts both."""
    from test_final_panel_api import SEIZURE, finding, span_of, submit_findings
    from work_plan_support import assign

    ns = build_round(tmp_path)
    resolve_and_add(ns)
    consolidated_id = submitted(ns)["submission_id"]
    env = ns.env
    c2 = doc("c2", "en")
    period, since = span_of(env, c2, "Neonatalzeit"), span_of(env, c2, "Seit 2")
    submit_findings(
        env,
        assign(env, c2, "ana", "annotate"),
        "sub-c2-ana",
        [finding("x1", SEIZURE, period, temporality="current")],
    )
    submit_findings(
        env,
        assign(env, c2, "ben", "annotate"),
        "sub-c2-ben",
        [
            finding("y1", SEIZURE, period, temporality="current"),
            finding("y2", STATUS, since, temporality="current"),
        ],
    )
    select_final(env, doc("c1", "en"), consolidated_id)
    select_final(env, c2, "sub-c2-ana")
    archive = final_archive(env, "tables-both")

    receipt = json.loads(archive.read("receipt.json"))
    assert receipt["compared_submission_ids"] == ["sub-c2-ben"]
    assert set(receipt["provenance_only_submission_ids"]) == {FIRST, SECOND}
    index = {r["submission_id"]: r for r in rows(archive.read("index.csv"))}
    assert index["sub-c2-ben"]["row_type"] == "compared"
    with zipfile.ZipFile(
        io.BytesIO(archive.read("compared-results.ontospan.zip"))
    ) as bundle:
        unit = json.loads(bundle.read(index["sub-c2-ben"]["bundle_entry"]))
    assert unit["annotation_set"]["annotation_set_id"] == "submission-sub-c2-ben"
    readme = " ".join(archive.read("README.txt").decode().split())
    assert "compared-results.ontospan.zip NOT final results" in readme
    assert '"compared" rows are not final results' in readme

    pairs = {r["document_id"]: r for r in rows(archive.read("agreement.csv"))}
    assert set(pairs) == {"c1-en", "c2-en"}
    direct = pairs["c2-en"]
    assert {direct["submission_a"], direct["submission_b"]} == {
        "sub-c2-ana",
        "sub-c2-ben",
    }
    assert (direct["equal"], direct["annotation_strict_f1"]) == ("1", f"{2 / 3:.4f}")
    summary = all_pairs_summary(archive)
    assert (summary["pooled"]["texts"], summary["pooled"]["pairs"]) == ("2", "2")
    # c1: 1 equal of 3 + 4 findings; c2: 1 equal of 1 + 2.
    assert summary["pooled"]["annotation_strict_f1"] == f"{2 * 2 / 10:.4f}"
    assert summary["macro_mean"]["annotation_strict_f1"] == (
        f"{(2 / 7 + 2 / 3) / 2:.4f}"
    )
    compared = [
        r for r in rows(archive.read("findings.csv")) if r["row_type"] == "compared"
    ]
    assert {r["annotation_id"] for r in compared} == {"y1", "y2"}


def test_work_after_a_consolidation_is_not_compared(tmp_path):
    """A third annotator submits on c1 after its consolidation: the result
    stays consolidated, so nothing is compared and c1 keeps its one pair."""
    from test_final_panel_api import SEIZURE, finding, span_of, submit_findings
    from work_plan_support import assign

    ns = build_round(tmp_path)
    resolve_and_add(ns)
    consolidated_id = submitted(ns)["submission_id"]
    env = ns.env
    c1 = doc("c1", "en")
    period = span_of(env, c1, "Neonatalzeit")
    submit_findings(
        env,
        assign(env, c1, "ana", "annotate"),
        "sub-c1-ana",
        [finding("z1", SEIZURE, period, temporality="current")],
    )
    select_final(env, c1, consolidated_id)
    archive = final_archive(env, "tables-third")

    receipt = json.loads(archive.read("receipt.json"))
    assert receipt.get("compared_submission_ids", []) == []
    assert "compared-results.ontospan.zip" not in archive.namelist()
    assert "sub-c1-ana" not in {
        r["submission_id"] for r in rows(archive.read("index.csv"))
    }
    pairs = rows(archive.read("agreement.csv"))
    assert [{p["submission_a"], p["submission_b"]} for p in pairs] == [{FIRST, SECOND}]


def test_one_annotator_has_no_pair_and_empty_summary(tmp_path):
    """A text accepted directly from its only annotator has no pair; the
    summary says so with empty values, not with an agreement of 1."""
    from test_final_panel_api import SEIZURE, finding, span_of, submit_findings
    from work_plan_support import assign, plan_env

    env = plan_env(tmp_path)
    c2 = doc("c2", "en")
    period = span_of(env, c2, "Neonatalzeit")
    submit_findings(
        env,
        assign(env, c2, "ana", "annotate"),
        "sub-c2-ana",
        [finding("x1", SEIZURE, period, temporality="current")],
    )
    select_final(env, c2, "sub-c2-ana")
    archive = final_archive(env, "tables-one")

    assert rows(archive.read("agreement.csv")) == []
    summary = all_pairs_summary(archive)
    for scope in ("macro_mean", "pooled"):
        assert (summary[scope]["texts"], summary[scope]["pairs"]) == ("0", "0")
        assert all(summary[scope][name] == "" for name in F1_COLUMNS), scope


def test_summary_without_pairs_has_no_values():
    summary = agreement_summary([])
    for scope in ("macro_mean", "pooled"):
        assert (summary[scope]["texts"], summary[scope]["pairs"]) == (0, 0)
        assert all(summary[scope][name] is None for name in F1_COLUMNS), scope
    assert all(summary["pooled"][name] == 0 for name in COUNT_COLUMNS)


def test_pairs_without_findings_still_agree():
    """Two empty submissions agree per pair, and so does their pooled row."""
    counts = dict.fromkeys(COUNT_COLUMNS, 0)
    values = dict.fromkeys(F1_COLUMNS, 1.0) | {"modifier_agreement": None}
    pooled = agreement_summary([AgreementPair("t1", "a", "b", values, counts)])[
        "pooled"
    ]
    assert pooled["annotation_strict_f1"] == 1.0
    assert pooled["modifier_agreement"] is None


def _payload(submissions: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "state": {"selections": []},
        "round_kinds": {},
        "content": {
            "documents": {
                "d1": {
                    "document": {"document_id": "d1", "language": "en"},
                    "variant": None,
                }
            },
            "submissions": submissions,
        },
    }


def _check(sid: str, author: str, decisions, own: list[str]) -> dict[str, Any]:
    return {
        "submission_id": sid,
        "origin_key": {
            "document_id": "d1",
            "annotator_id": author,
            "mode": "proposal_check",
        },
        "snapshots": [{"annotation": {"annotation_id": a}} for a in own],
        "decisions": [
            {
                "target": {"annotation_id": target, "version": "v"},
                "outcome": outcome,
                "replacement": {"annotation_id": replacement, "version": "v"}
                if replacement
                else None,
            }
            for target, outcome, replacement in decisions
        ],
    }


def _proposal(sid: str, annotation_id: str, tool: str = "tagger") -> Proposal:
    return Proposal(
        sid,
        tool,
        "2.0",
        ontospan.Annotation(
            annotation_id=annotation_id,
            layer_id="hpo",
            term_id="HP:0001250",
            document_level=True,
            provenance=ontospan.Provenance(
                actor=ontospan.Actor(actor_id="t", kind="tool"), method="tool"
            ),
        ),
    )


def test_agreement_separates_the_annotation_modes():
    """Two from-scratch submissions and one proposal check on a text: each pair
    names both modes, and the summary has rows per mode pair (#389)."""
    from t1_fixtures import annotation, unit

    def scratch(sid: str, author: str) -> dict[str, Any]:
        sub = _check(sid, author, [], [])
        sub["origin_key"]["mode"] = "independent"
        return sub

    payload = _payload(
        [
            scratch("s1", "ana"),
            scratch("s2", "ben"),
            _check("s3", "cleo", [], ["p1", "p2"]),
        ]
    )
    two = unit("d1")
    one = unit("d1", annotations=[annotation("p1", (6, 19))])
    units = [
        ExportedUnit(sid, "provenance", "p.zip", f"documents/{n:05d}.json", item)
        for n, (sid, item) in enumerate([("s1", two), ("s2", one), ("s3", two)])
    ]
    tables = build_agreement_csv(payload, units)
    pairs = rows(tables["agreement.csv"])
    assert list(pairs[0])[5:13] == [
        "submission_a",
        "pseudonym_a",
        "mode_a",
        "proposals_seen_a",
        "submission_b",
        "pseudonym_b",
        "mode_b",
        "proposals_seen_b",
    ]
    # Without the fact (older work) both stay empty: unknown (#602).
    assert {(p["proposals_seen_a"], p["proposals_seen_b"]) for p in pairs} == {("", "")}
    assert [
        (p["pseudonym_a"], p["mode_a"], p["pseudonym_b"], p["mode_b"]) for p in pairs
    ] == [
        ("ana", "scratch", "ben", "scratch"),
        ("ana", "scratch", "cleo", "proposals"),
        ("ben", "scratch", "cleo", "proposals"),
    ]
    summary = rows(tables["agreement-summary.csv"])
    assert list(summary[0])[:4] == ["scope", "modes", "texts", "pairs"]
    assert [(r["modes"], r["scope"], r["pairs"]) for r in summary] == [
        ("all", "macro_mean", "3"),
        ("all", "pooled", "3"),
        ("scratch-scratch", "macro_mean", "1"),
        ("scratch-scratch", "pooled", "1"),
        ("scratch-scratch-seen", "macro_mean", "0"),
        ("scratch-scratch-seen", "pooled", "0"),
        ("proposals-proposals", "macro_mean", "0"),
        ("proposals-proposals", "pooled", "0"),
        ("mixed", "macro_mean", "2"),
        ("mixed", "pooled", "2"),
    ]
    by = {(r["modes"], r["scope"]): r for r in summary}
    # ana and ben share one of two findings; ana and cleo agree fully.
    assert by["scratch-scratch", "pooled"]["annotation_strict_f1"] == f"{2 / 3:.4f}"
    assert by["mixed", "pooled"]["equal"] == "3"
    assert all(by["proposals-proposals", "pooled"][n] == "" for n in F1_COLUMNS)
    assert by["all", "pooled"]["equal"] == "4"


def test_a_scratch_pair_after_a_proposal_read_is_kept_apart():
    """Issue 602: when one of two people annotating from scratch had been
    given the tool proposals before, the pair counts as
    "scratch-scratch-seen", not "scratch-scratch"; the pair rows say who."""
    from t1_fixtures import annotation, unit

    def scratch(sid: str, author: str) -> dict[str, Any]:
        sub = _check(sid, author, [], [])
        sub["origin_key"]["mode"] = "independent"
        return sub

    payload = _payload(
        [scratch("s1", "ana"), scratch("s2", "ben"), scratch("s3", "cleo")]
    )
    payload["submission_proposals_seen"] = {
        "s1": {"seen": False, "at": None},
        "s2": {"seen": True, "at": "2026-11-02T08:00:00.000000Z"},
    }
    two = unit("d1")
    one = unit("d1", annotations=[annotation("p1", (6, 19))])
    units = [
        ExportedUnit(sid, "provenance", "p.zip", f"documents/{n:05d}.json", item)
        for n, (sid, item) in enumerate([("s1", two), ("s2", one), ("s3", two)])
    ]
    tables = build_agreement_csv(payload, units)
    pairs = rows(tables["agreement.csv"])
    assert [
        (
            p["pseudonym_a"],
            p["proposals_seen_a"],
            p["pseudonym_b"],
            p["proposals_seen_b"],
        )
        for p in pairs
    ] == [
        ("ana", "false", "ben", "true"),
        ("ana", "false", "cleo", ""),
        ("ben", "true", "cleo", ""),
    ]
    summary = {
        (r["modes"], r["scope"]): r["pairs"]
        for r in rows(tables["agreement-summary.csv"])
    }
    # Unknown (cleo) stays with scratch-scratch, as before the fact existed.
    assert summary["scratch-scratch", "pooled"] == "1"
    assert summary["scratch-scratch-seen", "pooled"] == "2"
    assert summary["all", "pooled"] == "3"


def test_changed_and_added_findings_are_counted_per_person():
    decisions = [
        ("p1", "confirmed", None),
        ("p2", "changed", "r2"),
        ("p3", "rejected", None),
        ("p4", "uncertain", None),
    ]
    payload = _payload(
        [
            _check("s1", "reader-0001", decisions, ["p1", "r2", "new"]),
            _check("s2", "reader-0002", [], ["own"]),
        ]
    )
    units = [
        ExportedUnit(
            "s1",
            "provenance",
            "provenance-results.ontospan.zip",
            "documents/00000.json",
            None,
        ),  # type: ignore[arg-type]
        ExportedUnit(
            "s2",
            "provenance",
            "provenance-results.ontospan.zip",
            "documents/00001.json",
            None,
        ),  # type: ignore[arg-type]
    ]
    proposals = [_proposal("s1", p) for p in ("p1", "p2", "p3", "p4")]
    table = rows(build_proposals_csv(payload, units, proposals))
    people = {r["pseudonym"]: r for r in table if r["row_type"] == "annotator"}
    keys = ("proposals", "confirmed", "rejected", "changed", "uncertain", "added")
    assert [people["reader-0001"][k] for k in keys] == ["4", "1", "1", "1", "1", "1"]
    assert (people["reader-0001"]["tool"], people["reader-0001"]["tool_version"]) == (
        "tagger",
        "2.0",
    )
    # A round without proposals names no tool; its findings are all added.
    assert people["reader-0002"]["tool"] == ""
    assert people["reader-0002"]["added"] == "1"
    # No selected result on the text: the tool's row compares nothing.
    [source] = [r for r in table if r["row_type"] == "source"]
    assert (source["texts"], source["precision"], source["recall"]) == ("0", "", "")

    context = SubmissionFacts(payload)
    origin = {
        a: finding_origin(context, "s1", _proposal("s1", a).annotation, {})
        for a in ("p1", "r2", "new", "p4")
    }
    assert origin == {
        "p1": "confirmed",
        "r2": "changed",
        "new": "added",
        "p4": "uncertain",
    }


def _pair(document_id: str, equal: int, size: int) -> AgreementPair:
    counts = dict.fromkeys(COUNT_COLUMNS, 0)
    counts.update(findings_a=size, findings_b=size, equal=equal)
    values = {name: None for name in F1_COLUMNS}
    values["annotation_strict_f1"] = equal / size
    return AgreementPair(document_id, "a", "b", values, counts)


def test_summary_means_texts_and_pools_counts():
    # Text 1: two pairs (1.0 and 0.5); text 2: one large pair (0.1).
    pairs = [_pair("t1", 2, 2), _pair("t1", 1, 2), _pair("t2", 1, 10)]
    summary = agreement_summary(pairs)
    macro, pooled = summary["macro_mean"], summary["pooled"]
    assert (macro["texts"], macro["pairs"]) == (2, 3)
    assert macro["annotation_strict_f1"] == pytest.approx((0.75 + 0.1) / 2)
    assert macro["term_f1"] is None
    assert pooled["equal"] == 4
    assert pooled["annotation_strict_f1"] == pytest.approx(2 * 4 / 28)


def test_carried_findings_name_their_origin(env):
    """Ana's v1 submission carried to v2 by its author and selected."""
    from browser_documents_scenarios import select
    from test_draft_sourced_inputs import _final_export, _finish
    from test_text_change_service import _carry, _submitted

    ana = _submitted(env, "ana")
    carried = _carry(env, ana["submission_id"])
    ana_v2 = _finish(env, "ana", carried.round)
    select(env.scenario, env.docs[1], ana_v2)
    archive = _final_export(env, "tables-carry")
    findings = rows(archive.read("findings.csv"))
    selected = [r for r in findings if r["row_type"] == "selected"]
    assert selected and {r["submission_kind"] for r in selected} == {"carry_forward"}
    assert {r["origin"] for r in selected} == {"carried"}
    assert {r["text_version"] for r in selected} == {"2"}
    earlier = [r for r in findings if r["row_type"] == "provenance"]
    assert {(r["origin"], r["text_version"]) for r in earlier} == {("scratch", "1")}
    # A carried result is no annotation of its own: nothing to compare.
    assert rows(archive.read("agreement.csv")) == []


def test_tool_chances_name_tools_as_the_proposals_do():
    tagger = {"actor_id": "t", "kind": "tool", "name": "tagger", "version": "2.0"}
    quiet = {"actor_id": "q", "kind": "tool", "name": "quiet", "version": "1"}
    person = {"actor_id": "p", "kind": "human"}
    by_t = {"provenance": {"actor": {"actor_id": "t", "kind": "tool"}}}
    unnamed = {"provenance": {"actor": {"actor_id": "loose", "kind": "tool"}}}
    chances = tool_chances(
        [
            ("d1", [tagger, quiet, person], {"annotations": [by_t]}),
            ("d2", [tagger], {"annotations": [by_t, unnamed]}),
            ("d3", [tagger, quiet], {"annotations": [by_t]}),
            # A later set of the same text where the tool proposed nothing
            # does not undo that it proposed there.
            ("d2", [tagger], {"annotations": []}),
        ]
    )
    assert chances == {
        ("tagger", "2.0"): {"d1": True, "d2": True, "d3": True},
        ("quiet", "1"): {"d1": False, "d3": False},
        # An annotation's actor that the set does not name: its id, no version.
        ("loose", ""): {"d2": True},
    }


def test_silent_texts_count_only_with_a_selected_result():
    from t1_fixtures import annotation, unit

    selected = {
        "submission_id": "s9",
        "origin_key": {
            "document_id": "d1",
            "annotator_id": "reader-0001",
            "mode": "annotate",
        },
        "snapshots": [],
        "decisions": [],
    }
    payload = _payload([selected])
    final = unit(
        "d1", annotations=[annotation("f1", (6, 19)), annotation("f2", (63, 76))]
    )
    units = [ExportedUnit("s9", "selected", "x.zip", "documents/00000.json", final)]
    chances = {
        ("quiet", "1"): {"d1": False, "d2": False},
        # Proposed on d1 without a proposal check: not compared.
        ("busy", "3"): {"d1": True},
    }
    table = rows(build_proposals_csv(payload, units, [], chances))
    assert [
        (r["tool"], r["texts"], r["proposals"], r["final_findings"], r["recall"])
        for r in table
    ] == [("quiet", "1", "0", "2", "0.0000")]


def _spanned(annotation_id: str, term_id: str, text: str, word: str) -> Any:
    start = text.index(word)
    return ontospan.Annotation(
        annotation_id=annotation_id,
        layer_id="hpo",
        term_id=term_id,
        mentions=(
            ontospan.Mention(
                segments=(
                    ontospan.Segment(start=start, end=start + len(word), text=word),
                ),
            ),
        ),
        provenance=ontospan.Provenance(
            actor=ontospan.Actor(actor_id="p", kind="human"), method="manual"
        ),
    )


def test_related_term_conflicts_flag_parent_and_child_terms_only():
    """#303: of two term conflicts, Seizure / Status epilepticus are related,
    Hypotonia / Areflexia are siblings. The F1 values stay as they are."""
    from t1_fixtures import HP_PATH

    from ontotator.exchange.final_tables import _related_term_conflicts

    text = "Seizures and weak tone."
    a = [
        _spanned("a1", "HP:0001250", text, "Seizures"),
        _spanned("a2", "HP:0001252", text, "weak tone"),
    ]
    b = [
        _spanned("b1", "HP:0002133", text, "Seizures"),
        _spanned("b2", "HP:0001284", text, "weak tone"),
    ]
    view = ontospan.ObographOntology.load(HP_PATH)
    layers: Any = {"hpo": object()}
    assert ontospan.agreement(a, b, text).term_conflicts == 2
    assert _related_term_conflicts(a, b, text, layers, lambda _layer: view) == 1
    # Without an ontology nothing is flagged.
    assert _related_term_conflicts(a, b, text, layers, None) == 0
    assert _related_term_conflicts(a, b, text, layers, lambda _layer: None) == 0
    assert "related_term_conflicts" in COUNT_COLUMNS


def test_hierarchy_credits_parent_and_child_with_the_same_values_half():
    """#600 / #636: Seizure / Status epilepticus (ancestor and descendant, same
    values) count half a match; Hypotonia / Areflexia (siblings) nothing; the
    same parent/child pair with another assertion nothing either."""
    from t1_fixtures import HP_PATH

    from ontotator.exchange.final_tables import (
        HIERARCHY_CREDIT,
        _hierarchy_credited,
        _related_term_conflicts,
    )

    text = "Seizures and weak tone."
    a = [
        _spanned("a1", "HP:0001250", text, "Seizures"),
        _spanned("a2", "HP:0001252", text, "weak tone"),
    ]
    b = [
        _spanned("b1", "HP:0002133", text, "Seizures"),
        _spanned("b2", "HP:0001284", text, "weak tone"),
    ]
    view = ontospan.ObographOntology.load(HP_PATH)
    layers: Any = {"hpo": object()}
    assert HIERARCHY_CREDIT == 0.5
    assert _hierarchy_credited(a, b, text, layers, lambda _layer: view) == 1
    # Without ontologies the hierarchy is unknown, not zero.
    assert _hierarchy_credited(a, b, text, layers, None) is None
    assert _hierarchy_credited(a, b, text, layers, lambda _layer: None) == 0
    absent = {"assertion": ontospan.models.AxisValue(value="absent", basis="chosen")}
    other = [b[0].model_copy(update={"axes": absent}), b[1]]
    assert _related_term_conflicts(a, other, text, layers, lambda _l: view) == 1
    assert _hierarchy_credited(a, other, text, layers, lambda _l: view) == 0
    assert "hierarchy_credited" in COUNT_COLUMNS
    assert "annotation_hierarchical_f1" in F1_COLUMNS


def test_hierarchical_f1_pools_the_credited_pairs_and_needs_every_ontology():
    counts = dict.fromkeys(COUNT_COLUMNS, 0) | {
        "findings_a": 6,
        "findings_b": 6,
        "equal": 1,
        "term_conflicts": 4,
        "related_term_conflicts": 3,
        "hierarchy_credited": 3,
        "a_only": 1,
        "b_only": 1,
    }
    values = dict.fromkeys(F1_COLUMNS, 0.0) | {"annotation_hierarchical_f1": 0.0}
    pair = AgreementPair("t1", "a", "b", values, counts)
    # The worked example of the design note: 2 x (1 + 0.5 x 3) / 12.
    pooled = agreement_summary([pair])["pooled"]
    assert pooled["annotation_hierarchical_f1"] == pytest.approx(2 * 2.5 / 12)
    assert pooled["annotation_tolerant_f1"] == pytest.approx(2 * 1 / 12)
    unknown = AgreementPair(
        "t2", "a", "b", values | {"annotation_hierarchical_f1": None}, counts
    )
    summary = agreement_summary([pair, unknown])
    assert summary["pooled"]["annotation_hierarchical_f1"] is None
    # The macro mean averages the pairs that have the value.
    assert summary["macro_mean"]["annotation_hierarchical_f1"] == 0.0
