from types import SimpleNamespace as Obj

import pytest

from models import Entity, Attribute, Relationship
from validator import validate_diagram
from foreign_keys import check_foreign_keys
from sql_generator import generate_sql


# Имитация запросов к базе данных
class FakeQuery:
    def __init__(self, rows):
        self.rows = rows

    def filter_by(self, **kwargs):
        return FakeQuery([
            row for row in self.rows
            if all(getattr(row, k) == v
                   for k, v in kwargs.items())
        ])

    def all(self):
        return self.rows


class FakeDB:
    def __init__(self, entities, attributes, relationships):
        self.data = {
            Entity: entities,
            Attribute: attributes,
            Relationship: relationships
        }

    def query(self, model):
        return FakeQuery(self.data[model])


# Подготовка тестовой ER-диаграммы
@pytest.fixture
def db():
    return FakeDB(
        [
            Obj(id=1, diagram_id=1, name="users"),
            Obj(id=2, diagram_id=1, name="orders")
        ],
        [
            Obj(entity_id=1, name="id",
                data_type="INTEGER",
                is_primary_key=True,
                is_foreign_key=False,
                is_nullable=False),
            Obj(entity_id=2, name="id",
                data_type="INTEGER",
                is_primary_key=True,
                is_foreign_key=False,
                is_nullable=False),
            Obj(entity_id=2, name="user_id",
                data_type="INTEGER",
                is_primary_key=False,
                is_foreign_key=True,
                is_nullable=False)
        ],
        [
            Obj(id=1, diagram_id=1,
                source_entity_id=1,
                target_entity_id=2,
                cardinality="1:N")
        ]
    )


# T2. Проверка корректности диаграммы
def test_empty_diagram(db):
    db.data[Entity].clear()
    assert not validate_diagram(db, 1)["valid"]


def test_valid_diagram(db):
    assert validate_diagram(db, 1)["valid"]


def test_duplicate_entities(db):
    db.data[Entity][1].name = "users"
    assert not validate_diagram(db, 1)["valid"]


def test_missing_attributes(db):
    db.data[Attribute].clear()
    result = validate_diagram(db, 1)
    assert any("отсутствуют атрибуты" in e
               for e in result["errors"])


def test_missing_primary_key(db):
    db.data[Attribute][0].is_primary_key = False
    result = validate_diagram(db, 1)
    assert any("отсутствует первичный ключ" in e
               for e in result["errors"])


def test_duplicate_attributes(db):
    db.data[Attribute][2].name = "id"
    result = validate_diagram(db, 1)
    assert any("повтор атрибута" in e
               for e in result["errors"])


def test_nullable_primary_key(db):
    db.data[Attribute][0].is_nullable = True
    result = validate_diagram(db, 1)
    assert any("допускает NULL" in e
               for e in result["errors"])


def test_invalid_cardinality(db):
    db.data[Relationship][0].cardinality = "X:Y"
    result = validate_diagram(db, 1)
    assert any("неверная кардинальность" in e
               for e in result["errors"])


def test_invalid_relationship(db):
    db.data[Relationship][0].target_entity_id = 999
    result = validate_diagram(db, 1)
    assert any("неверная сущность" in e
               for e in result["errors"])


# T2. Проверка внешних ключей
def test_valid_foreign_key(db):
    assert check_foreign_keys(db, 1) == []


def test_missing_foreign_key(db):
    db.data[Attribute].pop()
    assert check_foreign_keys(db, 1)


def test_foreign_key_type_mismatch(db):
    db.data[Attribute][2].data_type = "VARCHAR"
    assert check_foreign_keys(db, 1)


# T3. Проверка генерации SQL
def test_create_table(db):
    sql = generate_sql(db, 1)
    assert 'CREATE TABLE "users"' in sql
    assert 'CREATE TABLE "orders"' in sql


def test_primary_key_sql(db):
    assert 'PRIMARY KEY ("id")' in generate_sql(db, 1)


def test_foreign_key_sql(db):
    sql = generate_sql(db, 1)
    assert 'FOREIGN KEY ("user_id")' in sql
    assert 'REFERENCES "users" ("id")' in sql

