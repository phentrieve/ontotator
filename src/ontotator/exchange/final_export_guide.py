"""Plain-language guide (README.txt) and result table (index.csv) for a final export.

The analysis tables (findings.csv and the others) are in ``final_tables``.

Both are derived only from the frozen snapshot payload and the snapshot row, so
the same snapshot always yields byte-identical files. Nothing inside the
Ontospan bundles is renamed; the README explains the ontospan names instead.
"""

import csv
import io
import textwrap
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Any

from ontotator.domain.annotations import Annotation, AnnotationRef, AnnotationSnapshot
from ontotator.domain.resulting_findings import resulting_findings_of
from ontotator.domain.review import ReviewDecision
from ontotator.domain.scopes import is_review_like
from ontotator.domain.work_rounds import CARRY_ROUND_KINDS
from ontotator.exchange.spreadsheet import spreadsheet_row

INDEX_COLUMNS = (
    "row_type",
    "case_id",
    "language",
    "document_id",
    "text_version",
    "text_origin",
    "submission_id",
    "submission_kind",
    "author",
    "submitted_at",
    "findings",
    "archive_file",
    "bundle_entry",
    "annotation_set_id",
    "source_text_line",
    "warning_codes",
    "guideline_version",
    # Issue 602: "true" when the author had been given the text's tool
    # proposals before the submission, "false" when not, empty when unknown.
    "proposals_seen_before",
    "proposals_seen_at",
    # Issue 688: a lead's editorial correction of the submission (time, the
    # lead's pseudonym, reason); empty when it was not corrected.
    "corrected_at",
    "corrected_by",
    "correction_reason",
)
_ROW_ORDER = {
    "selected": 0,
    "omitted": 1,
    "compared": 2,
    "provenance": 3,
    "planned_out": 4,
}
_WIDTH = 76
# The texts taken out of the work plan (#338): present only when there are any.
PLANNED_OUT_FILE = "planned-out.csv"
PLANNED_OUT_COLUMNS = (
    "case_id",
    "language",
    "plan_revision",
    "planned_out_at",
    "reason",
    "final_result_kept",
)


def bundle_file(row_type: str) -> str:
    """The archive file of the Ontospan bundle of ``row_type`` (``selected``,
    ``provenance`` or ``compared``). Until #321 these were ``<row type>.t1.zip``."""
    return f"{row_type}-results.ontospan.zip"


def bundle_entry(index: int) -> str:
    """The entry name ``ontospan.write_bundle`` gives the unit at 0-based ``index``."""
    return f"documents/{index:05d}.json"


def submission_kind(
    submission: Mapping[str, Any], round_kinds: Mapping[str, str]
) -> str:
    kind = round_kinds.get(submission["submission_id"])
    # Text-change and handover rounds keep the submission kind carry_forward.
    if kind in CARRY_ROUND_KINDS:
        return "carry_forward"
    # D1: every review submission is a consolidation (migration 0020).
    if kind == "consolidation" or submission["origin_key"]["mode"] == "review":
        return "consolidation"
    if submission["origin_key"]["mode"] == "proposal_check":
        return "proposal_check"
    return "annotation"


def proposals_seen(payload: Mapping[str, Any], sid: str) -> tuple[str, str]:
    """``proposals_seen_before`` and ``proposals_seen_at`` of a submission as
    the tables write them: "true" or "false" and the time; both empty when
    unknown (older work, or a snapshot frozen before issue 602)."""
    fact = payload.get("submission_proposals_seen", {}).get(sid)
    if fact is None:
        return "", ""
    return ("true" if fact["seen"] else "false"), fact["at"] or ""


def _warning_codes(payload: Mapping[str, Any]) -> dict[tuple[str, str], list[str]]:
    codes: dict[tuple[str, str], set[str]] = {}
    for warning in payload["state"]["warnings"]:
        codes.setdefault((warning["case_id"], warning["language"]), set()).add(
            warning["code"]
        )
    return {key: sorted(values) for key, values in codes.items()}


def build_index_csv(
    payload: Mapping[str, Any],
    selected_order: Sequence[str],
    provenance_order: Sequence[str],
    compared_order: Sequence[str] = (),
) -> bytes:
    """One row per selection, omission, compared and provenance-only submission,
    and per text taken out of the work plan (``planned_out``, #338)."""
    content = payload["content"]
    documents: Mapping[str, Any] = content["documents"]
    submissions = {sub["submission_id"]: sub for sub in content["submissions"]}
    lines = {doc_id: number for number, doc_id in enumerate(documents, start=1)}
    recorded: Mapping[str, str] = payload.get("submission_recorded_at", {})
    corrections: Mapping[str, Mapping[str, str]] = payload.get(
        "submission_editorial_corrections", {}
    )
    round_kinds: Mapping[str, str] = payload["round_kinds"]
    guideline_versions: Mapping[str, int] = content["guideline_versions"]
    codes = _warning_codes(payload)

    def codes_for(case_id: str, language: str) -> str:
        return ";".join(codes.get((case_id, language), []))

    def submission_row(
        row_type: str,
        case_id: str,
        language: str,
        document_id: str,
        sid: str,
        archive: str,
        index: int,
    ) -> dict[str, str]:
        sub = submissions[sid]
        variant = documents[document_id]["variant"] or {}
        seen, seen_at = proposals_seen(payload, sid)
        correction = corrections.get(sid, {})
        return {
            "row_type": row_type,
            "case_id": case_id,
            "language": language,
            "document_id": document_id,
            "text_version": str(variant.get("version", "")),
            "text_origin": variant.get("origin") or "",
            "submission_id": sid,
            "submission_kind": submission_kind(sub, round_kinds),
            "author": sub["origin_key"]["annotator_id"],
            "submitted_at": recorded.get(sid, ""),
            "findings": str(_finding_count(sub)),
            "archive_file": archive,
            "bundle_entry": bundle_entry(index),
            "annotation_set_id": f"submission-{sid}",
            "source_text_line": str(lines[document_id]),
            "warning_codes": codes_for(case_id, language),
            "guideline_version": str(guideline_versions.get(sid, "")),
            "proposals_seen_before": seen,
            "proposals_seen_at": seen_at,
            "corrected_at": correction.get("corrected_at") or "",
            "corrected_by": correction.get("corrected_by") or "",
            "correction_reason": correction.get("reason") or "",
        }

    selected_index = {sid: index for index, sid in enumerate(selected_order)}
    table: list[dict[str, str]] = []
    for selection in payload["state"]["selections"]:
        sid = selection["submission_id"]
        table.append(
            submission_row(
                "selected",
                selection["case_id"],
                selection["language"],
                selection["document_id"],
                sid,
                bundle_file("selected"),
                selected_index[sid],
            )
        )
    for omission in payload["state"]["omissions"]:
        row = dict.fromkeys(INDEX_COLUMNS, "")
        row.update(
            row_type="omitted",
            case_id=omission["case_id"],
            language=omission["language"],
            warning_codes=codes_for(omission["case_id"], omission["language"]),
        )
        table.append(row)
    for item in payload.get("planned_out", []):
        row = dict.fromkeys(INDEX_COLUMNS, "")
        row.update(
            row_type="planned_out",
            case_id=item["case_id"],
            language=item["language"],
        )
        table.append(row)
    for row_type, order in (
        ("provenance", provenance_order),
        ("compared", compared_order),
    ):
        for index, sid in enumerate(order):
            document_id = submissions[sid]["origin_key"]["document_id"]
            entry = documents[document_id]
            variant = entry["variant"]
            case_id = variant["case_id"] if variant else document_id
            language = variant["language"] if variant else entry["document"]["language"]
            table.append(
                submission_row(
                    row_type,
                    case_id,
                    language,
                    document_id,
                    sid,
                    bundle_file(row_type),
                    index,
                )
            )
    table.sort(
        key=lambda r: (
            r["case_id"],
            r["language"],
            _ROW_ORDER[r["row_type"]],
            r["submission_id"],
        )
    )
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=INDEX_COLUMNS)
    writer.writeheader()
    writer.writerows(spreadsheet_row(row) for row in table)
    return out.getvalue().encode("utf-8-sig")


def build_planned_out_csv(payload: Mapping[str, Any]) -> bytes:
    """One row per text taken out of the work plan, in case and language order.

    ``planned_out_at`` is the time of the plan change in UTC, ``reason`` the
    reason entered with it (empty without one), ``final_result_kept`` "true"
    when the text had a final result, which stays in Ontotator unexported,
    and "false" otherwise.
    """
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=PLANNED_OUT_COLUMNS)
    writer.writeheader()
    for item in payload.get("planned_out", []):
        writer.writerow(
            spreadsheet_row(
                {
                    "case_id": item["case_id"],
                    "language": item["language"],
                    "plan_revision": str(item["revision"]),
                    "planned_out_at": item["planned_out_at"],
                    "reason": item.get("reason") or "",
                    "final_result_kept": (
                        "true" if item.get("final_result_kept") else "false"
                    ),
                }
            )
        )
    return out.getvalue().encode("utf-8-sig")


def planned_out_section(
    payload: Mapping[str, Any],
    listing: str = f"{PLANNED_OUT_FILE} lists the same, one row per text.",
) -> list[str]:
    """The README section on texts taken out of the work plan (#338).

    Empty for a snapshot frozen before the export recorded them, so its
    README stays as it was.
    """
    if "planned_out" not in payload:
        return []
    items = payload["planned_out"]
    out = ["", *_heading("Taken out of the work plan")]
    if not items:
        return [*out, "None."]
    out += _wrap(
        "These texts were planned for annotation until a lead turned Annotate "
        "off in the work plan. They are not part of this export. Texts taken "
        "out by the same plan change with the same reason are listed together "
        "under one line giving the plan revision of the case after the change, "
        'its time in UTC and the reason. A text marked "final result kept" '
        "had a final result; it stays in Ontotator and is not exported. " + listing
    )
    groups: dict[tuple[int, str, str], list[Mapping[str, Any]]] = {}
    for item in items:
        moment = item["planned_out_at"][:19].replace("T", " ") + " UTC"
        key = (item["revision"], moment, item.get("reason") or "")
        groups.setdefault(key, []).append(item)
    # Oldest change first; ties by revision and reason keep the order fixed.
    for revision, moment, reason in sorted(groups, key=lambda k: (k[1], k[0], k[2])):
        out.append("")
        out += _wrap(
            f"Plan revision {revision}, {moment}. "
            + (f"Reason: {reason}" if reason else "No reason was given.")
        )
        texts = ", ".join(
            f"{item['case_id']} ({item['language']}"
            + (", final result kept)" if item.get("final_result_kept") else ")")
            for item in sorted(
                groups[(revision, moment, reason)],
                key=lambda item: (item["case_id"], item["language"]),
            )
        )
        out += _wrap(texts, "  ", "  ")
    return out


def _heading(title: str, rule: str = "-") -> list[str]:
    return [title, rule * len(title)]


def _wrap(text: str, first: str = "", rest: str = "") -> list[str]:
    return textwrap.wrap(
        text, width=_WIDTH, initial_indent=first, subsequent_indent=rest
    )


def _utc(value: datetime) -> str:
    moment = (
        value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
    )
    return moment.strftime("%Y-%m-%d %H:%M:%S UTC")


def _has_draft_inputs(payload: Mapping[str, Any]) -> bool:
    return any(
        entry.get("source_draft_snapshot_id") is not None
        for entries in payload.get("round_inputs", {}).values()
        for entry in entries
    )


def build_readme(
    payload: Mapping[str, Any],
    *,
    snapshot_id: str,
    snapshot_sha256: str,
    snapshot_created_at: datetime,
    provenance_ids: Sequence[str],
    compared_ids: Sequence[str] = (),
) -> bytes:
    key = payload["project"]
    name = payload.get("project_name") or key
    state = payload["state"]
    checks = any(
        sub["origin_key"]["mode"] == "proposal_check"
        for sub in payload["content"]["submissions"]
    )
    consolidations = any(
        submission_kind(sub, payload["round_kinds"]) == "consolidation"
        for sub in payload["content"]["submissions"]
    )
    planned_out = payload.get("planned_out", [])
    out: list[str] = [*_heading("Ontotator final export", "="), ""]
    out += [
        f"Project:          {name if name == key else f'{name} ({key})'}",
        f"Snapshot ID:      {snapshot_id}",
        f"Snapshot SHA-256: {snapshot_sha256}",
        f"Snapshot time:    {_utc(snapshot_created_at)}",
        "",
        *_heading("Summary"),
        f"{'Selected final results:':<35}{len(state['selections'])}",
        f"{'Omitted text and language pairs:':<35}{len(state['omissions'])}",
        f"{'Warnings acknowledged at export:':<35}{len(state['warnings'])}",
        f"{'Provenance-only submissions:':<35}{len(provenance_ids)}",
        *(
            [f"{'Compared submissions:':<35}{len(compared_ids)}"]
            if compared_ids
            else []
        ),
        *(
            [f"{'Taken out of the work plan:':<35}{len(planned_out)}"]
            if "planned_out" in payload
            else []
        ),
        "",
        *_heading("What is in this archive"),
        "README.txt          This guide.",
        "index.csv           One row per selected result, omission and provenance",
        "                    or compared submission, with the file and entry that",
        "                    holds it.",
        *(
            [
                "                    Texts taken out of the work plan have rows of",
                '                    row_type "planned_out".',
            ]
            if planned_out
            else []
        ),
        bundle_file("selected"),
        "                    The selected final results as an Ontospan bundle.",
    ]
    if provenance_ids:
        out += [
            bundle_file("provenance"),
            "                    Earlier submissions that selected results refer to",
            "                    through carried or merged findings, and the",
            "                    uncorrected original of a result a lead corrected",
            "                    editorially. Not final results.",
        ]
    if compared_ids:
        out += [
            bundle_file("compared"),
            "                    NOT final results: the other annotators' work on",
            "                    texts whose result was accepted directly, kept only",
            "                    to compute agreement.csv.",
        ]
    if planned_out:
        out += [
            f"{PLANNED_OUT_FILE:<20}The texts taken out of the work plan: plan",
            "                    revision, time and reason of the change.",
        ]
    out += [
        "source-texts.jsonl  The exact text versions the results refer to, one JSON",
        "                    object per line.",
        "findings.csv        One row per finding of every submission in the",
        "                    bundles: term, values, modifiers, origin, passages.",
        "agreement.csv       Agreement of every two annotators on each text version",
        "                    the bundles hold, earlier versions included (F1).",
        "agreement-summary.csv",
        "                    The same for the project: mean over the texts and",
        "                    pooled over all pairs, and per pair of modes.",
        "proposals.csv       Per tool and annotator what became of the proposals;",
        "                    per tool its precision and recall against the final",
        "                    results.",
        "receipt.json        Audit receipt: selections, warnings, omissions, review",
        "                    decisions and the SHA-256 of every other file, including",
        "                    this README and the tables.",
    ]
    if checks:
        out += [
            "  proposal_checks   Per tool proposal of a proposal check: confirmed,",
            "                    rejected, corrected or uncertain, with the proposal's",
            "                    ref; plus the findings the person added.",
        ]
    if consolidations:
        out += [
            "  consolidations    Per consolidation: how each finding came about,",
            "                    matched (taken over automatically), decided or added",
            "                    by the consolidator.",
        ]
    out += [
        "",
        *_heading("How to read it"),
        *_wrap(
            'Start with index.csv. Only rows with row_type "selected" are final '
            "results; the other row types are explained below.",
            "- ",
            "  ",
        ),
        *_wrap(
            "An Ontospan bundle is a ZIP with manifest.json and documents/NNNNN.json, one file "
            'per submission. index.csv names the file in "bundle_entry".',
            "- ",
            "  ",
        ),
        *_wrap(
            "An original text (first version, not a translation) that is the only "
            "text of its case in a bundle has no case_id and no variant in its "
            "document, as in ontospan 1.0: its case ID is then its document_id. "
            "Translations and corrected versions always carry both. index.csv "
            'gives the case of every row in "case_id".',
            "- ",
            "  ",
        ),
        *_wrap(
            "Text positions are Unicode code points into the text of the matching line "
            'of source-texts.jsonl (column "source_text_line").',
            "- ",
            "  ",
        ),
        *_wrap(
            "In the CSV files a cell that starts with =, +, -, @, a tab or a "
            "carriage return, unless it is a plain number such as -1, gets an "
            "extra apostrophe in front, so that a spreadsheet shows it as text "
            "instead of running it as a formula; so does a cell that starts with "
            "an apostrophe. To get the exact value, for example of covered_text, "
            "remove one leading apostrophe from every cell that starts with one. "
            "The bundles and source-texts.jsonl hold every value unchanged.",
            "- ",
            "  ",
        ),
        *_wrap(
            'In findings.csv "mentions" gives each passage of a finding as '
            '"start-end"; the parts of a passage that is interrupted are joined by '
            '"+", passages by ";". "covered_text" quotes them the same way. A '
            'finding of the whole text has both empty. "origin" is scratch, '
            "confirmed, changed, added or uncertain (a proposal left open), "
            "carried, or for a consolidation matched, decided or added.",
            "- ",
            "  ",
        ),
        *_wrap(
            "findings.csv has one row per finding of each submission in the "
            "bundles, so a text with several submissions lists its findings "
            'several times. row_type is that of index.csv: keep "selected" to '
            'analyse the final results only. "pseudonym" is the person ("author" '
            'in index.csv). Each "value_<axis>" column holds one value field, '
            'for example value_assertion; "defaulted_values" names the value '
            'fields nobody chose, "modifiers" the modifier term IDs, both joined '
            'by ";". "unresolved" is "yes" when the finding still carries a '
            "reviewer's uncertain flag.",
            "- ",
            "  ",
        ),
        *_wrap(
            "agreement.csv compares, per text, the annotations of every two "
            "people that the bundles hold, with ontospan's matching: strict needs "
            "the same passage, tolerant an overlapping one; term_f1 compares the "
            "terms with their values. annotation_hierarchical_f1 is the tolerant "
            "value in which a pair of a parent and a child term (at any distance "
            "in the pinned ontology release) with the same values on overlapping "
            "text counts half a match; sibling terms count nothing. Span "
            "annotation has no countable negatives, "
            "so only F1 values are given, no kappa. modifier_agreement is the "
            "share of matched findings with the same modifiers. mode_a and mode_b "
            'are "scratch" (annotation from scratch) or "proposals" (annotation '
            "from proposals); proposals_seen_a and proposals_seen_b are "
            "proposals_seen_before of index.csv.",
            "- ",
            "  ",
        ),
        *_wrap(
            "The counts behind these values follow in agreement.csv: findings_a "
            "and findings_b (findings of person a and b), equal (same term, "
            "values and passage), compatible (same term and values, overlapping "
            "passage), axis_conflicts (same term, other values), term_conflicts "
            "(other term on overlapping text), a_only and b_only (no partner), "
            "the same per passage (mentions_*) and per term (terms_*), "
            "modifiers_compared (matched findings) with modifiers_agreeing, and "
            "related_term_conflicts: the term_conflicts whose terms are ancestor "
            "and descendant in the ontology, whatever their values (a flag), and "
            "hierarchy_credited: those of them with the same values, each "
            "counting 0.5 in annotation_hierarchical_f1, so "
            "annotation_hierarchical_f1 = 2 x (equal + compatible + 0.5 x "
            "hierarchy_credited) / (findings_a + findings_b); another weight can "
            "be computed from the same counts.",
            "- ",
            "  ",
        ),
        *_wrap(
            'agreement-summary.csv has two rows per value of "modes": "all" '
            '(every pair), "scratch-scratch", "scratch-scratch-seen", '
            '"proposals-proposals" and "mixed". '
            "Two people annotating from proposals start from the same proposals, "
            "so their agreement runs higher; compare the mode rows when a project "
            'mixes both. "scratch-scratch-seen" holds the pairs from scratch in '
            "which at least one of the two had seen the tool proposals before "
            '(proposals_seen "true"); they are not in "scratch-scratch". '
            '"macro_mean" averages each value over the pairs of a '
            "text, then over the texts; its count columns are empty on purpose, "
            'since a mean of counts means nothing. "pooled" computes each value '
            "from the counts summed over the pairs and lists those sums. Without "
            'any pair both rows have "pairs" 0 and empty values.',
            "- ",
            "  ",
        ),
        *_wrap(
            "proposals.csv names each tool and version as the imported proposals "
            "recorded them; proposals copied to a corrected text version count "
            'for the tool that produced them. Rows "annotator" count the '
            "decisions of each person's proposal checks; "
            'rows "source" compare the tool\'s proposals with the '
            "selected final result of the same text (tolerant matching): "
            "precision = matched / proposals, recall = matched / final_findings. "
            "Recall counts every text with a selected result on which a proposal "
            "set naming the tool was imported, also where the tool proposed "
            "nothing: there all final findings are misses. Columns a row type "
            'does not use stay empty: "annotator" rows fill submissions to '
            'added, "source" rows (one per tool) texts to recall.',
            "- ",
            "  ",
        ),
        *_wrap("Author labels are pseudonyms.", "- ", "  "),
        *(
            _wrap(
                'submission_kind "proposal_check" is annotation from proposals: the '
                "person went through the tool's proposals one by one. Their decisions "
                'are under "proposal_checks" in receipt.json.',
                "- ",
                "  ",
            )
            if checks
            else []
        ),
        *(
            _wrap(
                'Every finding of a consolidation has provenance method "merged" in '
                'the bundle. "consolidations" in receipt.json tells them apart: '
                'origin "matched" (all annotators agreed, taken over automatically), '
                '"decided" (the consolidator resolved the group or changed the '
                'finding; "decision" is auto, keep or choose, "edited" marks a '
                'change after the decision) or "added" (the '
                "consolidator added it outside the groups).",
                "- ",
                "  ",
            )
            if consolidations
            else []
        ),
        *_wrap(
            "submitted_at is the time the server recorded the submission, in UTC. "
            "It is empty for exports prepared before this column existed.",
            "- ",
            "  ",
        ),
        *_wrap(
            '"provenance" rows are earlier submissions referenced by carried or merged '
            "findings, and the uncorrected original of a result a lead corrected "
            "editorially, not final results.",
            "- ",
            "  ",
        ),
        *(
            _wrap(
                '"planned_out" rows are texts a lead took out of the work plan '
                "(Annotate off). They have no result in this archive; "
                f"{PLANNED_OUT_FILE} gives the plan revision, the time and the "
                "reason of the change.",
                "- ",
                "  ",
            )
            if planned_out
            else []
        ),
        *(
            _wrap(
                '"compared" rows are not final results. They are the other '
                "annotators' work on a text whose result was accepted directly, "
                f"without consolidation, kept in {bundle_file('compared')} only to "
                "compute agreement.csv. Leave them out when you analyse the final "
                "results.",
                "- ",
                "  ",
            )
            if compared_ids
            else []
        ),
        *_wrap(
            "guideline_ref in each annotation set names the project guideline version "
            "the result was made under, as urn:ontotator:{project}:guidelines:v{n}"
            "#sha256={hash}; guideline_version in index.csv gives the number. When no "
            "version was recorded, guideline_ref is null and guideline_version is "
            "empty. The guideline texts are not part of "
            "this archive; read them in Ontotator.",
            "- ",
            "  ",
        ),
        *_wrap(
            'proposals_seen_before in index.csv is "true" when the author had '
            "been given the tool proposals of any version of the text before the "
            "submission (a proposal check, a consolidation or a read-only view), "
            'with the first time in proposals_seen_at; "false" when not. It is '
            "empty when unknown: Ontotator records such reads since 0.17.0, so "
            "older submissions have it empty, never false. An annotation from "
            'scratch with "true" is no blinded annotation; its annotation set in '
            'the bundle then has "blind": false.',
            "- ",
            "  ",
        ),
        *(
            _wrap(
                "corrected_at, corrected_by and correction_reason in index.csv "
                "name a formal editorial correction a lead made to a submitted "
                "annotation (a mention boundary, a modifier linked to its text, "
                "an exact duplicate removed): when, the lead's pseudonym and why. "
                "The row's results are the corrected version; submitted_at stays "
                "the time the author submitted. agreement.csv compares the "
                "author's submission as submitted, before the correction. The "
                "columns are empty for a submission no lead corrected.",
                "- ",
                "  ",
            )
            if payload.get("submission_editorial_corrections")
            else []
        ),
        *(
            _wrap(
                "Findings carried from a draft frozen at a text change name "
                '"source_draft_snapshot_id" in receipt.json instead of '
                '"source_submission_id"; that draft is not part of this archive.',
                "- ",
                "  ",
            )
            if _has_draft_inputs(payload)
            else []
        ),
        *_wrap(
            "Names inside the bundles (bundle_id, set ids, field names) follow the "
            "ontospan format and are kept unchanged on purpose.",
            "- ",
            "  ",
        ),
        "",
        *_heading("Omitted"),
    ]
    omissions = sorted(state["omissions"], key=lambda o: (o["case_id"], o["language"]))
    out += [
        line
        for o in omissions
        for line in _wrap(
            f"{o['case_id']} ({o['language']}): no final result was selected. "
            "No other submission was substituted."
        )
    ] or ["None."]
    out += planned_out_section(payload)
    out += ["", *_heading("Warnings acknowledged at export")]
    groups: dict[tuple[str, str], list[Mapping[str, Any]]] = {}
    for warning in state["warnings"]:
        groups.setdefault((warning["case_id"], warning["language"]), []).append(warning)
    if not groups:
        out.append("None.")
    for (case_id, language), items in sorted(groups.items()):
        out.append(f"{case_id} ({language})")
        for warning in items:
            out += _wrap(f"{warning['reason']} [{warning['code']}]", "  - ", "    ")
    out += [
        "",
        *_heading("Verify"),
        *_wrap(
            'Compute the SHA-256 of each file and compare it with "files" in '
            "receipt.json. receipt.json itself is not listed there."
        ),
    ]
    return ("\n".join(out) + "\n").encode("utf-8")


def guide_files(
    payload: Mapping[str, Any],
    *,
    snapshot_id: str,
    snapshot_sha256: str,
    snapshot_created_at: datetime,
) -> dict[str, bytes]:
    """README.txt and index.csv, ordered exactly as the worker serializes bundles."""
    selected_ids = set(payload["selected_submission_ids"])
    compared_ids = set(payload.get("compared_submission_ids", []))
    ordered = [sub["submission_id"] for sub in payload["content"]["submissions"]]
    selected_order = [sid for sid in ordered if sid in selected_ids]
    compared_order = [sid for sid in ordered if sid in compared_ids]
    provenance_order = [
        sid for sid in ordered if sid not in selected_ids | compared_ids
    ]
    files = {
        "README.txt": build_readme(
            payload,
            snapshot_id=snapshot_id,
            snapshot_sha256=snapshot_sha256,
            snapshot_created_at=snapshot_created_at,
            provenance_ids=provenance_order,
            compared_ids=compared_order,
        ),
        "index.csv": build_index_csv(
            payload, selected_order, provenance_order, compared_order
        ),
    }
    if payload.get("planned_out"):
        files[PLANNED_OUT_FILE] = build_planned_out_csv(payload)
    return files


def _ref(raw: Mapping[str, Any] | None) -> AnnotationRef | None:
    if not raw:
        return None
    return AnnotationRef.model_construct(
        annotation_id=raw["annotation_id"], version=raw["version"]
    )


def _finding_count(sub: Mapping[str, Any]) -> int:
    """The submission's findings as its T1 unit holds them (#707): a lead's
    corrected copy counts once, a stale proposal version or a copy left next
    to a rejected or replaced proposal not at all. Reads only ids, versions
    and decisions, so the stored payload is not validated again."""
    review_like = is_review_like(sub["origin_key"]["mode"])
    if not review_like or not sub.get("decisions"):
        return len(sub.get("snapshots", []))
    snapshots = [
        AnnotationSnapshot.model_construct(
            annotation=Annotation.model_construct(
                annotation_id=raw["annotation"]["annotation_id"]
            ),
            version=raw.get("version", ""),
        )
        for raw in sub.get("snapshots", [])
    ]
    decisions = [
        ReviewDecision.model_construct(
            target=_ref(raw["target"]),
            outcome=raw["outcome"],
            replacement=_ref(raw.get("replacement")),
        )
        for raw in sub.get("decisions", [])
    ]
    return len(
        resulting_findings_of(snapshots, decisions, review_like=review_like).snapshots
    )
