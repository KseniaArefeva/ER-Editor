from __future__ import annotations

import argparse
import os
from datetime import datetime, timezone
from itertools import product
from pathlib import Path
from time import perf_counter_ns
from typing import Sequence

import pandas as pd
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

# The collector always uses its own in-memory database, never DATABASE_URL.
os.environ["DATABASE_URL"] = "sqlite://"

from database import Base
from models import Attribute, Diagram, Entity, Project, Relationship
from validator import validate_diagram


DEFAULT_OUTPUT_PATH = (
    Path(__file__).resolve().parent
    / "artifacts"
    / "validation_measurements.csv"
)


def collect_validation_measurements(
    output_path: str | Path = DEFAULT_OUTPUT_PATH,
    repeats: int = 5,
    profiles: Sequence[tuple[int, int, int]] | None = None,
) -> pd.DataFrame:
    if repeats < 1:
        raise ValueError("Число повторов должно быть не меньше одного")

    if profiles is None:
        profiles = list(
            product(
                (2, 5, 10, 20),
                (2, 5),
                (0, 1, 5),
            )
        )
        profiles = [
            (entity_count, attrs_per_entity, relationship_count)
            for entity_count, attrs_per_entity, relationship_count in profiles
            if relationship_count <= entity_count * 2
        ]
    if len(profiles) < 4:
        raise ValueError("Нужно не менее четырёх профилей размера диаграммы")
    if any(
        entities < 2 or attrs_per_entity < 1 or relationships < 0
        for entities, attrs_per_entity, relationships in profiles
    ):
        raise ValueError("Профиль диаграммы содержит недопустимое число элементов")

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine, autoflush=False)
    records: list[dict[str, int | float | str]] = []

    try:
        with session_factory() as db:
            for profile_number, (
                entities_count,
                attributes_per_entity,
                relationships_count,
            ) in enumerate(profiles, start=1):
                project = Project(name=f"Benchmark project {profile_number}")
                db.add(project)
                db.flush()

                diagram = Diagram(
                    project_id=project.id,
                    name=f"Benchmark diagram {profile_number}",
                )
                db.add(diagram)
                db.flush()

                entities = [
                    Entity(
                        diagram_id=diagram.id,
                        name=f"entity_{profile_number}_{index}",
                    )
                    for index in range(entities_count)
                ]
                db.add_all(entities)
                db.flush()

                attributes = []
                for entity in entities:
                    for attribute_index in range(attributes_per_entity):
                        is_primary_key = attribute_index == 0
                        attributes.append(
                            Attribute(
                                entity_id=entity.id,
                                name=f"attribute_{attribute_index}",
                                data_type="INTEGER",
                                is_primary_key=is_primary_key,
                                is_foreign_key=False,
                                is_nullable=not is_primary_key,
                            )
                        )
                db.add_all(attributes)

                relationships = [
                    Relationship(
                        diagram_id=diagram.id,
                        source_entity_id=entities[index % entities_count].id,
                        target_entity_id=entities[(index + 1) % entities_count].id,
                        cardinality="1:N",
                    )
                    for index in range(relationships_count)
                ]
                db.add_all(relationships)
                db.flush()

                validate_diagram(db, diagram.id)
                for _ in range(repeats):
                    started_ns = perf_counter_ns()
                    validate_diagram(db, diagram.id)
                    duration_ms = (perf_counter_ns() - started_ns) / 1_000_000
                    records.append(
                        {
                            "diagram_id": diagram.id,
                            "entities_count": entities_count,
                            "attributes_count": (
                                entities_count * attributes_per_entity
                            ),
                            "relationships_count": relationships_count,
                            "duration_ms": duration_ms,
                            "measured_at": datetime.now(timezone.utc).isoformat(),
                        }
                    )

            db.rollback()
    finally:
        engine.dispose()

    measurements = pd.DataFrame(records)
    output_file = Path(output_path)
    output_file.parent.mkdir(parents=True, exist_ok=True)
    measurements.to_csv(output_file, index=False)
    return measurements


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Замер времени validate_diagram на отдельных тестовых "
            "ER-диаграммах в in-memory SQLite"
        )
    )
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH)
    args = parser.parse_args()

    measurements = collect_validation_measurements(
        output_path=args.output,
        repeats=args.repeats,
    )
    print(f"Записано замеров: {len(measurements)}")
    print(f"Размеры диаграмм: {measurements['diagram_id'].nunique()}")
    print(f"CSV: {args.output}")


if __name__ == "__main__":
    main()
