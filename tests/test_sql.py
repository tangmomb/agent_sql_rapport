from decimal import Decimal

import pytest

from sql_report_agent.database import report_database
from sql_report_agent.tools.postgres import postgres_value
from sql_report_agent.tools.sql import SqlToolError, collect_result, validate_query


@pytest.mark.parametrize(
    "query",
    [
        "",
        "SHOW search_path",
        "UPDATE data.videos SET title = 'test'",
        "WITH changed AS (DELETE FROM data.videos RETURNING id) SELECT id FROM changed",
        "SELECT id INTO TEMP report_videos FROM data.videos",
        "SELECT id FROM data.videos FOR UPDATE",
        "SELECT 1; SELECT 2",
        "SELECT 1; -- note\nSELECT 2",
        "SELECT 1\x00",
    ],
)
def test_query_restrictions(query: str) -> None:
    with pytest.raises(SqlToolError):
        validate_query(query)


@pytest.mark.parametrize(
    "query",
    [
        "WITH sample AS (SELECT id FROM data.videos) SELECT id FROM sample ORDER BY id;",
        "SELECT 1 AS x UNION ALL SELECT 2",
        "-- note\nSELECT 1; -- note finale",
        "SELECT published_at::date FROM data.videos",
    ],
)
def test_valid_postgres_queries(query: str) -> None:
    validate_query(query)


def test_full_result_and_preview() -> None:
    result = collect_result(
        ("id", "ratio", "title"),
        ((i, Decimal("3.5") if i == 6 else None, "é" * 220) for i in range(1, 8)),
        max_rows=7,
        max_result_bytes=16_000,
        convert=postgres_value,
    )
    assert result.rows[-2] == (6, 3.5, "é" * 220)
    assert result.preview() == {
        "columns": ["id", "ratio", "title"],
        "types": ["integer", "real", "text"],
        "rows": [[i, None, "é" * 200 + "…"] for i in range(1, 6)],
        "row_count": 7,
    }


def test_result_limits() -> None:
    with pytest.raises(SqlToolError, match="alias"):
        collect_result(("id", "id"), [], 3, 100, postgres_value)
    with pytest.raises(SqlToolError, match="3 lignes"):
        collect_result(("id",), [(1,), (2,), (3,), (4,)], 3, 100, postgres_value)
    with pytest.raises(SqlToolError, match="volumineux"):
        collect_result(("title",), [("é" * 220,)], 3, 100, postgres_value)


def test_reports_require_the_ionis_database(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REPORT_DATABASE_URL", "dbname=another_database")
    with pytest.raises(SqlToolError, match="rag_ionis"), report_database():
        pytest.fail("A connection to another database was accepted")
