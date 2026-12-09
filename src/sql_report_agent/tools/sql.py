"""Valider les requêtes PostgreSQL et borner leurs résultats."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import NotRequired, TypedDict

from sqlglot import exp, parse, tokenize
from sqlglot.errors import SqlglotError
from sqlglot.tokens import TokenType

SqlValue = str | int | float | None
SqlRow = tuple[SqlValue, ...]

MAX_QUERY_BYTES = 32_768
MAX_VALUE_BYTES = 1_000_000
PREVIEW_TEXT_LENGTH = 200


class SqlToolError(ValueError):
    """Erreur SQL exploitable par l'appelant pour corriger sa requête."""


class SqlPreview(TypedDict):
    columns: list[str]
    types: list[str]
    rows: list[list[SqlValue]]
    row_count: int


class ColumnInfo(TypedDict):
    name: str
    type: str
    nullable: bool
    primary_key_position: int | None


class ForeignKey(TypedDict):
    column: str
    referenced_table: str
    referenced_column: str


class TableDescription(TypedDict):
    name: str
    kind: str
    columns: list[ColumnInfo]
    foreign_keys: list[ForeignKey]
    sample_columns: NotRequired[list[str]]
    sample_rows: NotRequired[list[list[SqlValue]]]


def preview_row(row: SqlRow) -> list[SqlValue]:
    return [
        value[:PREVIEW_TEXT_LENGTH] + "…"
        if isinstance(value, str) and len(value) > PREVIEW_TEXT_LENGTH
        else value
        for value in row
    ]


@dataclass(frozen=True, slots=True)
class SqlResult:
    columns: tuple[str, ...]
    types: tuple[str, ...]
    rows: tuple[SqlRow, ...]

    def preview(self) -> SqlPreview:
        return SqlPreview(
            columns=list(self.columns),
            types=list(self.types),
            rows=[preview_row(row) for row in self.rows[:5]],
            row_count=len(self.rows),
        )


def validate_query(query: str) -> None:
    if len(query.encode("utf-8")) > MAX_QUERY_BYTES:
        raise SqlToolError("Requête SQL trop longue.")
    if "\x00" in query:
        raise SqlToolError("La requête SQL contient un caractère NUL.")
    try:
        tokens = tokenize(query, read="postgres")
        statements = [
            node for node in parse(query, read="postgres") if not isinstance(node, exp.Semicolon)
        ]
    except (SqlglotError, RecursionError) as error:
        raise SqlToolError("Fournir une seule requête SELECT valide.") from error

    if not tokens or tokens[0].token_type not in {TokenType.SELECT, TokenType.WITH}:
        raise SqlToolError("Seules les requêtes SELECT ou WITH … SELECT sont autorisées.")
    if len(statements) != 1:
        raise SqlToolError("Fournir une seule requête SELECT valide.")
    (statement,) = statements
    if not isinstance(statement, (exp.Select, exp.SetOperation)) or statement.find(
        exp.DML, exp.DDL, exp.Into, exp.Command, exp.Pragma, exp.Lock
    ):
        raise SqlToolError("Fournir une seule requête SELECT en lecture seule.")


def column_type(values: set[type]) -> str:
    if not values:
        return "null"
    if values <= {int, float}:
        return "real" if float in values else "integer"
    return "text" if values == {str} else "mixed"


def collect_result(
    columns: tuple[str, ...],
    raw_rows: Iterable[tuple[object, ...]],
    max_rows: int,
    max_result_bytes: int,
    convert: Callable[[object], SqlValue],
) -> SqlResult:
    if len(set(columns)) != len(columns):
        raise SqlToolError("Les noms de colonnes doivent être uniques. Ajouter des alias.")
    rows: list[SqlRow] = []
    types: list[set[type]] = [set() for _ in columns]
    result_bytes = 0
    for raw_row in raw_rows:
        if len(rows) >= max_rows:
            raise SqlToolError(
                f"Résultat au-delà de {max_rows} lignes. "
                "Filtrer, agréger ou ajouter un LIMIT explicite."
            )
        row = tuple(map(convert, raw_row))
        for observed, value in zip(types, row, strict=True):
            result_bytes += 32 + (len(value.encode("utf-8")) if isinstance(value, str) else 0)
            if value is not None:
                observed.add(type(value))
        if result_bytes > max_result_bytes:
            raise SqlToolError("Résultat trop volumineux. Réduire les lignes ou colonnes.")
        rows.append(row)
    return SqlResult(columns, tuple(map(column_type, types)), tuple(rows))
