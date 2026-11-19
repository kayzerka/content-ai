"""
V5 structured expert retrieval.

Read-only access to Chrzanowska combination candidates.
Unapproved OCR/candidate data must never become approved evidence.
"""

import sqlite3
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]

DB_PATH = (
    ROOT
    / "info_Baza_Taro"
    / "chrzanowska_expert_module"
    / "chrzanowska_taro.sqlite"
)


def _connect():
    if not DB_PATH.is_file():
        raise FileNotFoundError(str(DB_PATH))

    con = sqlite3.connect(
        f"file:{DB_PATH.as_posix()}?mode=ro",
        uri=True,
    )
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA query_only=ON")
    return con


def _validate_arcana(value):
    if isinstance(value, bool):
        raise ValueError("Invalid Arcana number")

    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValueError("Invalid Arcana number") from None

    if str(value) != str(number):
        raise ValueError("Invalid Arcana number")

    if not 0 <= number <= 21:
        raise ValueError("Arcana number must be 0..21")

    return str(number)


def search_combinations(
    left_arcana,
    right_arcana,
    *,
    limit=10,
    approved_only=False,
):
    """
    Search existing candidate IDs.

    Candidate IDs are not verified identifications.
    No approval is inferred from pair_complete or sequence_status.
    """

    left = _validate_arcana(left_arcana)
    right = _validate_arcana(right_arcana)

    if isinstance(limit, bool) or not isinstance(limit, int):
        raise ValueError("limit must be an integer")

    if not 1 <= limit <= 50:
        raise ValueError("limit must be 1..50")

    with _connect() as con:
        rows = con.execute(
            """
            SELECT
                row_id,
                pdf_page,
                source_line,
                raw_pair,
                left_raw,
                right_raw,
                left_orientation,
                right_orientation,
                left_candidate,
                right_candidate,
                left_evidence,
                right_evidence,
                sequence_status,
                review_priority,
                approval,
                pair_complete,
                data_status
            FROM combinations
            WHERE left_candidate = ?
              AND right_candidate = ?
              AND (
                  ? = 0
                  OR (
                      approval = 'APPROVED'
                      AND data_status = 'VERIFIED'
                      AND pair_complete = 1
                  )
              )
            ORDER BY pdf_page, source_line, row_id
            LIMIT ?
            """,
            (left, right, int(approved_only), limit),
        ).fetchall()

    results = []

    for row in rows:
        item = dict(row)

        # Fail closed: only an explicit approved state
        # can qualify for approved evidence.
        approved = (
            item["approval"] == "APPROVED"
            and item["data_status"] == "VERIFIED"
            and item["pair_complete"] == 1
        )

        if approved_only and not approved:
            continue

        item["expert_approved"] = approved
        item["evidence_status"] = (
            "APPROVED_EVIDENCE"
            if approved
            else "UNVERIFIED_CANDIDATE"
        )

        results.append(item)

    return {
        "source": "Хшановська — Таро. Интерпретация",
        "left_arcana": left,
        "right_arcana": right,
        "mode": (
            "approved_only"
            if approved_only
            else "research"
        ),
        "results": results,
        "count": len(results),
        "status": (
            "RESULTS_FOUND"
            if results
            else "NO_RELEVANT_EVIDENCE"
        ),
    }


def get_ocr_context(pdf_page, source_line, radius=3):
    """
    Return unverified OCR lines around a candidate.
    OCR context is never expert-approved evidence.
    """

    if not isinstance(pdf_page, int) or pdf_page < 1:
        raise ValueError("Invalid PDF page")

    if not isinstance(source_line, int) or source_line < 1:
        raise ValueError("Invalid source line")

    if not isinstance(radius, int) or not 0 <= radius <= 10:
        raise ValueError("Invalid radius")

    with _connect() as con:
        row = con.execute(
            """
            SELECT ocr_text
            FROM source_pages
            WHERE pdf_page = ?
            """,
            (pdf_page,),
        ).fetchone()

    if row is None:
        return {
            "status": "PAGE_NOT_FOUND",
            "evidence_status": "OCR_UNVERIFIED",
            "text": "",
        }

    lines = (row["ocr_text"] or "").splitlines()

    start = max(0, source_line - 1 - radius)
    end = min(len(lines), source_line + radius)

    return {
        "status": "OCR_CONTEXT",
        "evidence_status": "OCR_UNVERIFIED",
        "pdf_page": pdf_page,
        "source_line": source_line,
        "text": "\n".join(lines[start:end]),
    }
