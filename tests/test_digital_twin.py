import os

os.environ.setdefault("DATABASE_URL", "sqlite://")

import joblib
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sklearn.linear_model import LinearRegression

from collect_validation_times import collect_validation_measurements
from digital_twin import (
    FEATURE_COLUMNS,
    load_model_bundle,
    predict_duration_ms,
    train_model,
)


def test_collect_train_and_predict(tmp_path):
    dataset_path = tmp_path / "measurements.csv"
    model_path = tmp_path / "model.joblib"
    plot_path = tmp_path / "predictions.png"
    profiles = [
        (2, 2, 0),
        (3, 3, 1),
        (4, 2, 2),
        (5, 4, 3),
        (6, 3, 4),
        (7, 5, 5),
        (8, 2, 6),
        (9, 4, 7),
    ]

    measurements = collect_validation_measurements(
        output_path=dataset_path,
        repeats=2,
        profiles=profiles,
    )
    assert len(measurements) == len(profiles) * 2
    assert set(FEATURE_COLUMNS).issubset(measurements.columns)
    assert (measurements["duration_ms"] > 0).all()

    metrics = train_model(dataset_path, model_path, plot_path)
    assert metrics["samples_count"] == len(measurements)
    assert metrics["mae_ms"] >= 0
    assert metrics["rmse_ms"] >= 0
    assert model_path.exists()
    assert plot_path.exists()

    bundle = load_model_bundle(model_path)
    prediction = predict_duration_ms(
        bundle,
        entities_count=4,
        attributes_count=8,
        relationships_count=2,
    )
    assert prediction >= 0


def test_training_rejects_too_few_diagrams(tmp_path):
    dataset_path = tmp_path / "measurements.csv"
    pd.DataFrame(
        [
            {
                "diagram_id": 1,
                "entities_count": 2,
                "attributes_count": 4,
                "relationships_count": 1,
                "duration_ms": 1.0,
            }
        ]
    ).to_csv(dataset_path, index=False)

    with pytest.raises(ValueError, match="четырёх разных диаграмм"):
        train_model(
            dataset_path,
            tmp_path / "model.joblib",
            tmp_path / "plot.png",
        )


def test_prediction_rejects_negative_counts():
    with pytest.raises(ValueError, match="не может быть отрицательным"):
        predict_duration_ms(
            {
                "model": None,
                "features": list(FEATURE_COLUMNS),
                "training_ranges": {},
                "mae_ms": 0.0,
                "rmse_ms": 0.0,
            },
            entities_count=-1,
            attributes_count=0,
            relationships_count=0,
        )


def test_predict_endpoint_returns_estimate(tmp_path, monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    import Rest
    from database import Base, get_db
    from models import Attribute, Diagram, Entity, Project

    training_features = pd.DataFrame(
        [
            {"entities_count": 1, "attributes_count": 2, "relationships_count": 0},
            {"entities_count": 2, "attributes_count": 4, "relationships_count": 1},
            {"entities_count": 3, "attributes_count": 6, "relationships_count": 2},
            {"entities_count": 4, "attributes_count": 8, "relationships_count": 3},
        ]
    )
    model = LinearRegression().fit(training_features, [1.0, 2.0, 3.0, 4.0])
    model_path = tmp_path / "model.joblib"
    joblib.dump(
        {
            "model": model,
            "features": list(FEATURE_COLUMNS),
            "mae_ms": 0.1,
            "rmse_ms": 0.2,
            "training_ranges": {
                column: [
                    float(training_features[column].min()),
                    float(training_features[column].max()),
                ]
                for column in FEATURE_COLUMNS
            },
        },
        model_path,
    )
    monkeypatch.setattr(Rest, "DEFAULT_MODEL_PATH", model_path)

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    test_session_factory = sessionmaker(bind=engine)
    with test_session_factory() as db:
        project = Project(name="Digital twin test")
        db.add(project)
        db.flush()
        diagram = Diagram(project_id=project.id, name="Test diagram")
        db.add(diagram)
        db.flush()
        first_entity = Entity(diagram_id=diagram.id, name="first")
        second_entity = Entity(diagram_id=diagram.id, name="second")
        db.add_all([first_entity, second_entity])
        db.flush()
        db.add_all(
            [
                Attribute(
                    entity_id=entity.id,
                    name="id",
                    data_type="INTEGER",
                    is_primary_key=True,
                    is_nullable=False,
                )
                for entity in (first_entity, second_entity)
            ]
        )
        db.commit()
        diagram_id = diagram.id

    def override_get_db():
        with test_session_factory() as db:
            yield db

    Rest.app.dependency_overrides[get_db] = override_get_db
    try:
        client = TestClient(Rest.app)
        response = client.post(
            "/predict",
            json={"diagram_id": diagram_id},
        )
        metrics_response = client.get("/metrics")
        monkeypatch.setattr(
            Rest,
            "DEFAULT_MODEL_PATH",
            tmp_path / "missing-model.joblib",
        )
        untrained_response = client.post(
            "/predict",
            json={"diagram_id": diagram_id},
        )
    finally:
        Rest.app.dependency_overrides.pop(get_db, None)
        engine.dispose()

    assert response.status_code == 200
    body = response.json()
    assert body["diagram_id"] == diagram_id
    assert body["features"] == {
        "entities_count": 2,
        "attributes_count": 2,
        "relationships_count": 0,
    }
    assert body["estimated_duration_ms"] >= 0
    assert body["model_metrics"] == {"mae_ms": 0.1, "rmse_ms": 0.2}
    assert metrics_response.status_code == 200
    assert untrained_response.status_code == 503
