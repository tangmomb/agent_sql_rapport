"""Accéder au catalogue et aux données d'analyse PostgreSQL en lecture seule."""

import math
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date, datetime, time
from decimal import Decimal
from typing import ClassVar
from uuid import UUID

import psycopg
from psycopg import sql
from psycopg.errors import QueryCanceled

from sql_report_agent.tools.sql import (
    MAX_VALUE_BYTES,
    ColumnInfo,
    ForeignKey,
    SqlResult,
    SqlToolError,
    SqlValue,
    TableDescription,
    collect_result,
    preview_row,
    validate_query,
)


def postgres_value(value: object) -> SqlValue:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, Decimal):
        value = (
            int(value)
            if value.is_finite() and value == value.to_integral_value()
            else (float(value))
        )
    if isinstance(value, float) and math.isfinite(value):
        return value
    if value is None or isinstance(value, int):
        return value
    if isinstance(value, (date, datetime, time)):
        return value.isoformat()
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, str):
        if len(value.encode("utf-8")) > MAX_VALUE_BYTES:
            raise SqlToolError("Valeur PostgreSQL trop volumineuse. Réduire la colonne.")
        return value
    raise SqlToolError("Type PostgreSQL non pris en charge. Convertir la valeur en texte.")


@dataclass(frozen=True, slots=True)
class PostgresTools:
    engine: ClassVar[str] = "PostgreSQL"
    dsn: str = field(repr=False)
    timeout_seconds: float = 5.0
    max_rows: int = 10_000
    max_result_bytes: int = 8_000_000

    @contextmanager
    def _connect(self) -> Iterator[psycopg.Connection]:
        try:
            db = psycopg.connect(self.dsn, connect_timeout=5)
        except psycopg.Error as error:
            raise SqlToolError(
                "Connexion à PostgreSQL impossible. Vérifier REPORT_DATABASE_URL et le tunnel."
            ) from error
        try:
            db.read_only = True
            db.execute("SET LOCAL search_path TO pg_catalog, data")
            db.execute(
                "SELECT pg_catalog.set_config('statement_timeout', %s, true)",
                (str(max(1, round(self.timeout_seconds * 1000))),),
            )
            yield db
        except QueryCanceled as error:
            raise SqlToolError(f"Délai SQL dépassé ({self.timeout_seconds:g} s).") from error
        except psycopg.Error as error:
            message = error.diag.message_primary or str(error)
            raise SqlToolError(f"Erreur PostgreSQL : {message}") from error
        finally:
            db.close()

    def list_tables(self) -> list[str]:
        with self._connect() as db:
            return [
                f"data.{name}"
                for (name,) in db.execute(
                    """SELECT DISTINCT table_name FROM information_schema.columns
                       WHERE table_schema = 'data' ORDER BY table_name"""
                )
            ]

    def describe_table(
        self, table: str, *, sample_columns: tuple[str, ...] = ()
    ) -> TableDescription:
        name = table.removeprefix("data.")
        with self._connect() as db:
            entries = db.execute(
                """SELECT c.column_name, format_type(a.atttypid, a.atttypmod),
                          c.is_nullable = 'YES',
                          array_position(i.indkey::smallint[], a.attnum)
                              - array_lower(i.indkey::smallint[], 1) + 1,
                          t.table_type
                   FROM information_schema.columns c
                   JOIN information_schema.tables t USING (table_schema, table_name)
                   JOIN pg_namespace n ON n.nspname = c.table_schema
                   JOIN pg_class r ON r.relnamespace = n.oid AND r.relname = c.table_name
                   JOIN pg_attribute a ON a.attrelid = r.oid AND a.attname = c.column_name
                   LEFT JOIN pg_index i ON i.indrelid = r.oid AND i.indisprimary
                   WHERE c.table_schema = 'data' AND c.table_name = %s
                   ORDER BY c.ordinal_position""",
                (name,),
            ).fetchall()
            if not entries:
                raise SqlToolError(f"Table ou vue inconnue : {table}. Utiliser list_tables().")
            columns = [
                ColumnInfo(name=column, type=kind, nullable=nullable, primary_key_position=pk)
                for column, kind, nullable, pk, _ in entries
            ]
            keys = db.execute(
                """SELECT src.attname, parent.relname, dst.attname
                   FROM pg_constraint k
                   JOIN pg_class child ON child.oid = k.conrelid
                   JOIN pg_class parent ON parent.oid = k.confrelid
                   JOIN pg_namespace n ON n.oid = child.relnamespace
                   JOIN LATERAL unnest(k.conkey, k.confkey) AS pair(src_num, dst_num) ON true
                   JOIN pg_attribute src ON src.attrelid = child.oid AND src.attnum = pair.src_num
                   JOIN pg_attribute dst ON dst.attrelid = parent.oid AND dst.attnum = pair.dst_num
                   WHERE k.contype = 'f' AND n.nspname = 'data' AND child.relname = %s
                     AND parent.relnamespace = n.oid
                     AND has_column_privilege(child.oid, src.attnum, 'SELECT')
                     AND has_column_privilege(parent.oid, dst.attnum, 'SELECT')
                   ORDER BY src.attname, parent.relname, dst.attname""",
                (name,),
            )
            description = TableDescription(
                name=f"data.{name}",
                kind="view" if entries[0][4] == "VIEW" else "table",
                columns=columns,
                foreign_keys=[
                    ForeignKey(column=src, referenced_table=f"data.{parent}", referenced_column=dst)
                    for src, parent, dst in keys
                ],
            )
            if not sample_columns:
                return description
            if not set(sample_columns) <= {column["name"] for column in columns}:
                raise SqlToolError("Utiliser des colonnes accessibles de la table pour l'exemple.")
            if len(set(sample_columns)) != len(sample_columns):
                raise SqlToolError("Les colonnes d'exemple doivent être distinctes.")
            selection = sql.SQL(", ").join(map(sql.Identifier, sample_columns))
            samples = db.execute(
                sql.SQL("SELECT {} FROM {} LIMIT 3").format(selection, sql.Identifier("data", name))
            )
            description["sample_columns"] = list(sample_columns)
            description["sample_rows"] = [
                preview_row(tuple(map(postgres_value, row))) for row in samples
            ]
            return description

    def run_sql(self, query: str) -> SqlResult:
        validate_query(query, dialect="postgres")
        with self._connect() as db, db.cursor(name="report_result") as cursor:
            cursor.itersize = 32
            cursor.execute(query)
            if cursor.description is None:
                raise SqlToolError("La requête doit renvoyer des colonnes.")
            return collect_result(
                tuple(column.name for column in cursor.description),
                cursor,
                self.max_rows,
                self.max_result_bytes,
                postgres_value,
            )
