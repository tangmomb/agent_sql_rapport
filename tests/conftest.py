import pytest

from sql_report_agent.tools.postgres import PostgresTools
from sql_report_agent.tools.sql import SqlResult, SqlToolError, TableDescription


@pytest.fixture
def postgres(monkeypatch: pytest.MonkeyPatch) -> PostgresTools:
    videos = tuple((index, f"vidéo-{index}") for index in range(1, 7))
    months = (("avril", 7.86), ("novembre", 14.31))
    monthly_query = "SELECT 'avril' AS mois, 7.86 AS taux UNION ALL SELECT 'novembre', 14.31"
    peak_query = (
        f"WITH mois AS ({monthly_query}) SELECT mois, taux FROM mois ORDER BY taux DESC LIMIT 1"
    )
    results = {
        "SELECT * FROM data.videos ORDER BY id": SqlResult(
            ("id", "title"), ("integer", "text"), videos
        ),
        "SELECT COUNT(*) AS count FROM data.videos": SqlResult(("count",), ("integer",), ((6,),)),
        "SELECT 42 AS total": SqlResult(("total",), ("integer",), ((42,),)),
        "SELECT 42 AS total, 17 AS autre": SqlResult(
            ("total", "autre"), ("integer", "integer"), ((42, 17),)
        ),
        "SELECT 1 AS n": SqlResult(("n",), ("integer",), ((1,),)),
        monthly_query: SqlResult(("mois", "taux"), ("text", "real"), months),
        peak_query: SqlResult(("mois", "taux"), ("text", "real"), months[-1:]),
    }

    def run_sql(_self: PostgresTools, query: str) -> SqlResult:
        if query == "SELECT absent FROM data.videos":
            raise SqlToolError("Erreur PostgreSQL : la colonne « absent » n’existe pas")
        return results[query]

    def describe(
        _self: PostgresTools, table: str, *, sample_columns: tuple[str, ...] = ()
    ) -> TableDescription:
        assert table == "data.videos"
        result = TableDescription(
            name=table,
            kind="table",
            columns=[
                {"name": "id", "type": "integer", "nullable": False, "primary_key_position": 1},
                {"name": "title", "type": "text", "nullable": False, "primary_key_position": None},
            ],
            foreign_keys=[],
        )
        if sample_columns:
            assert sample_columns == ("title",)
            result["sample_columns"] = ["title"]
            result["sample_rows"] = [[title] for _, title in videos[:3]]
        return result

    monkeypatch.setenv("REPORT_DATABASE_URL", "dbname=rag_ionis")
    monkeypatch.setenv("REPORT_SSH_HOST", "")
    monkeypatch.setattr(PostgresTools, "list_tables", lambda self: ["data.videos"])
    monkeypatch.setattr(PostgresTools, "describe_table", describe)
    monkeypatch.setattr(PostgresTools, "run_sql", run_sql)
    return PostgresTools("dbname=rag_ionis")
