"""Local database-layer tests using a fake Supabase boundary."""

from __future__ import annotations

from types import SimpleNamespace
from pathlib import Path

from app.database.queries import (
    count_complaints_by_category,
    fetch_complaints_by_category,
    fetch_complaints_by_status,
    fetch_investigations_for_complaint,
    fetch_resolutions_for_complaint,
)
from scripts.seed_data import CATEGORY_COUNTS, generate_dataset, seed_data


class FakeQuery:
    def __init__(self, table: "FakeTable") -> None:
        self.table = table
        self.rows = table.rows

    def select(self, _columns: str) -> "FakeQuery":
        return self

    def eq(self, column: str, value: object) -> "FakeQuery":
        self.rows = [row for row in self.rows if row.get(column) == value]
        return self

    def range(self, start: int, end: int) -> "FakeQuery":
        self.rows = self.rows[start : end + 1]
        return self

    def order(self, _column: str, desc: bool = False) -> "FakeQuery":
        return self

    def limit(self, count: int) -> "FakeQuery":
        self.rows = self.rows[:count]
        return self

    def execute(self) -> SimpleNamespace:
        return SimpleNamespace(data=self.rows, error=None)


class FakeTable:
    def __init__(self, database: "FakeSupabase", name: str) -> None:
        self.database = database
        self.name = name
        self.rows = database.tables.setdefault(name, [])

    def upsert(self, rows: list[dict], on_conflict: str) -> "FakeTable":
        existing = {row[on_conflict]: row for row in self.rows}
        existing.update({row[on_conflict]: row for row in rows})
        self.rows[:] = list(existing.values())
        return self

    def select(self, columns: str) -> FakeQuery:
        return FakeQuery(self)

    def eq(self, column: str, value: object) -> FakeQuery:
        return FakeQuery(self).eq(column, value)

    def range(self, start: int, end: int) -> FakeQuery:
        return FakeQuery(self).range(start, end)

    def execute(self) -> SimpleNamespace:
        return SimpleNamespace(data=self.rows, error=None)


class FakeSupabase:
    def __init__(self) -> None:
        self.tables: dict[str, list[dict]] = {}

    def table(self, name: str) -> FakeTable:
        return FakeTable(self, name)


def test_deterministic_dataset_distribution_and_relationships() -> None:
    first = generate_dataset()
    second = generate_dataset()
    assert first == second
    complaints, investigations, resolutions = first
    assert len(complaints) == 100
    assert {category: sum(row["category"] == category for row in complaints) for category in CATEGORY_COUNTS} == CATEGORY_COUNTS
    complaint_ids = {row["id"] for row in complaints}
    assert all(row["complaint_id"] in complaint_ids for row in investigations + resolutions)
    assert any(row["outcome"] == "successful" for row in resolutions)
    assert any(row["outcome"] == "failed" for row in resolutions)
    assert any(row["outcome_verified"] for row in resolutions)
    assert any(not row["outcome_verified"] for row in resolutions)
    assert any(row["investigation_status"] == "pending" for row in investigations)


def test_seed_inserts_and_is_idempotent() -> None:
    database = FakeSupabase()
    first = seed_data(database)
    second = seed_data(database)
    assert first == second == {"complaints": 100, "investigations": 106, "resolutions": 110}
    assert len(database.tables["complaints"]) == 100
    assert len(database.tables["investigations"]) == 106
    assert len(database.tables["resolutions"]) == 110


def test_query_helpers_filter_and_preserve_relationships() -> None:
    database = FakeSupabase()
    seed_data(database)
    complaint = database.tables["complaints"][0]
    assert fetch_complaints_by_category(complaint["category"], client=database)
    assert fetch_complaints_by_status(complaint["status"], client=database)
    assert fetch_investigations_for_complaint(complaint["id"], client=database)
    assert fetch_resolutions_for_complaint(complaint["id"], client=database)
    counts = count_complaints_by_category(client=database)
    assert counts == CATEGORY_COUNTS


def test_schema_declares_database_constraints() -> None:
    schema = (Path(__file__).parents[2] / "database" / "schema.sql").read_text()
    assert "create table if not exists public.complaints" in schema
    assert "create table if not exists public.investigations" in schema
    assert "create table if not exists public.resolutions" in schema
    assert "complaint_id text not null unique" in schema
    assert "category in" in schema
    assert "status in" in schema
    assert "outcome in" in schema
    assert "on delete cascade" in schema
    assert "investigation_status <> 'confirmed' or confirmed_cause is not null" in schema


def test_a_complaint_can_have_multiple_resolution_attempts() -> None:
    _, _, resolutions = generate_dataset()
    counts: dict[str, int] = {}
    for resolution in resolutions:
        counts[resolution["complaint_id"]] = counts.get(resolution["complaint_id"], 0) + 1
    assert max(counts.values()) > 1
