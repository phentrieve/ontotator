"""Issue 712: generated letters reviewed against a structured profile.

The profile is the source, tagged ``en-x-profile``; each letter is a machine
translation of it, also an English one. Reviewers who read English and the
letter's language need no language confirmation.
"""

import json

import pytest
from auth_harness import logged_in
from sqlalchemy import insert, select, update
from t1_builders import native_unit, translation_unit
from t1_fixtures import bundle, create_project, run_import
from test_auth_api import _app
from work_plan_support import plan_all

from ontotator.assignments.eligibility import reading_language
from ontotator.storage.tables import DocumentRow, UserLanguageRow, UserRow

PROFILE = (
    "Case profile (blinded)\n\nAge at presentation: 6 years\nSex: female\n\n"
    "Observed phenotypic features:\n- Seizure\n- Generalized hypotonia\n\n"
    "Excluded phenotypic features:\n- Microcephaly\n"
)
LETTERS = {
    "en": "Dear colleague,\n\nI am referring a 6-year-old girl with seizures.\n",
    "de": "Sehr geehrte Kollegin,\n\nich überweise ein 6-jähriges Mädchen.\n",
    "fr": "Chère consœur,\n\nje vous adresse une fillette de 6 ans.\n",
}
BASE = "/api/v1/projects/proj"


@pytest.mark.parametrize(
    "code,language",
    [
        ("en-x-profile", "en"),
        ("de-CH-x-hpo", "de-CH"),
        ("en-X-profile", "en"),
        ("en", "en"),
        ("pt-BR", "pt-BR"),
    ],
)
def test_reading_language_drops_only_the_private_use_part(code, language):
    assert reading_language(code) == language


def test_letters_from_a_profile_are_reviewed_and_exported(tmp_path):
    app = _app(tmp_path)
    db = app.state.repo.db
    create_project(db)
    profile = native_unit("D1-0001-profile", "en-x-profile", PROFILE, case_id="D1-0001")
    letters = [
        translation_unit(
            f"D1-0001-letter-{language}",
            language,
            text,
            source=profile,
            checks=(("zero_leak", True),),
            provider="anthropic",
            model="anthropic/claude-sonnet-5.5",
            run_id="d1-letters-1",
        )
        for language, text in LETTERS.items()
    ]
    imported = run_import(db, bundle(tmp_path / "b.zip", [profile, *letters]))
    assert imported.status == "succeeded", imported.error
    with db.transaction() as conn:
        statuses = dict(
            conn.execute(
                select(DocumentRow.document_id, DocumentRow.translation_status)
            ).all()
        )
    assert statuses == {
        "D1-0001-profile": None,
        "D1-0001-letter-en": "ready_for_review",
        "D1-0001-letter-de": "ready_for_review",
        "D1-0001-letter-fr": "ready_for_review",
    }
    plan_all(db, "proj")
    lead = logged_in(app, "leader", projects={"proj": ["lead"]}, assignments=[])
    reviewer = logged_in(app, "alice", projects={"proj": ["annotator"]}, assignments=[])
    user = app.state.accounts.get_by_username("alice")
    with db.transaction() as conn:
        conn.execute(
            update(UserRow)
            .where(UserRow.id == user.id)
            .values(qualification="Clinical geneticist")
        )
        for language in ("en", "de", "fr"):
            conn.execute(
                insert(UserLanguageRow).values(user_id=user.id, language=language)
            )
    forms = {
        "en": dict(
            decision="rejected",
            clinical_change=True,
            categories=["addition"],
            rationale="LEAK: The letter names the suspected syndrome.",
        ),
        # Accepted with a remark: no clinical change, a rationale.
        "de": dict(
            decision="accepted_unchanged",
            clinical_change=False,
            rationale="The wording is stiff.",
        ),
        "fr": dict(decision="accepted_unchanged", clinical_change=False),
    }
    for language, form in forms.items():
        # No confirm_language: en-x-profile is read in English.
        response = lead.post(
            f"{BASE}/assignments",
            json={
                "rows": [
                    {"document_id": f"D1-0001-letter-{language}", "username": "alice"}
                ],
                "task": "translation_review",
            },
        )
        assert response.status_code == 200, response.text
        assert response.json()["refused"] == [], response.text
        assignment = response.json()["created"][0]["id"]
        opened = reviewer.get(f"/api/v1/translation-reviews/{assignment}")
        assert opened.status_code == 200, opened.text
        workspace = opened.json()
        assert workspace["source"]["variant"]["language"] == "en-x-profile"
        saved = reviewer.put(
            f"/api/v1/translation-reviews/{assignment}/draft",
            json={
                "expected_revision": workspace["draft"]["revision"],
                "text": workspace["text"],
                "form": form,
            },
        )
        assert saved.status_code == 200, saved.text
        submitted = reviewer.post(
            f"/api/v1/translation-reviews/{assignment}/submit",
            json={"expected_revision": saved.json()["revision"]},
        )
        assert submitted.status_code == 200, submitted.text
    job_id = lead.post(f"{BASE}/exports/translation-reviews").json()["job_id"]
    job = app.state.jobs.claim(job_id, "test")
    result = app.state.jobs.run(job, "test")
    assert result.status == "succeeded", result.error
    rows = [
        json.loads(line)
        for line in db.blobs.get(result.result["sha256"]).decode().splitlines()
    ]
    assert [
        (
            row["reviewed_variant"]["document_id"],
            row["reviewed_variant"]["language"],
            row["source_variant"]["document_id"],
            row["source_variant"]["language"],
            row["decision"],
            row["rationale"] is not None,
            row["categories"],
            row["reviewed_variant"]["translation"]["model"],
            row["reviewed_variant"]["translation"]["checks"],
        )
        for row in rows
    ] == [
        (
            "D1-0001-letter-en",
            "en",
            "D1-0001-profile",
            "en-x-profile",
            "rejected",
            True,
            ["addition"],
            "anthropic/claude-sonnet-5.5",
            [{"code": "zero_leak", "passed": True, "detail": None}],
        ),
        (
            "D1-0001-letter-de",
            "de",
            "D1-0001-profile",
            "en-x-profile",
            "accepted_unchanged",
            True,
            [],
            "anthropic/claude-sonnet-5.5",
            [{"code": "zero_leak", "passed": True, "detail": None}],
        ),
        (
            "D1-0001-letter-fr",
            "fr",
            "D1-0001-profile",
            "en-x-profile",
            "accepted_unchanged",
            False,
            [],
            "anthropic/claude-sonnet-5.5",
            [{"code": "zero_leak", "passed": True, "detail": None}],
        ),
    ]
    assert rows[0]["rationale"].startswith("LEAK:")
