from __future__ import annotations

import argparse
import math
from pathlib import Path
from typing import Any

import joblib
import pandas as pd
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error
from sklearn.model_selection import GroupShuffleSplit


ROOT_DIR = Path(__file__).resolve().parent
ARTIFACTS_DIR = ROOT_DIR / "artifacts"
DEFAULT_DATASET_PATH = ARTIFACTS_DIR / "validation_measurements.csv"
DEFAULT_MODEL_PATH = ARTIFACTS_DIR / "digital_twin_model.joblib"
DEFAULT_PLOT_PATH = ARTIFACTS_DIR / "validation_predictions.png"

FEATURE_COLUMNS = (
    "entities_count",
    "attributes_count",
    "relationships_count",
)
TARGET_COLUMN = "duration_ms"


def train_model(
    dataset_path: str | Path = DEFAULT_DATASET_PATH,
    model_path: str | Path = DEFAULT_MODEL_PATH,
    plot_path: str | Path = DEFAULT_PLOT_PATH,
) -> dict[str, Any]:
    data = pd.read_csv(dataset_path)
    required_columns = ["diagram_id", *FEATURE_COLUMNS, TARGET_COLUMN]
    missing_columns = sorted(set(required_columns) - set(data.columns))
    if missing_columns:
        raise ValueError(
            "В датасете отсутствуют столбцы: "
            + ", ".join(missing_columns)
        )
    if data.empty:
        raise ValueError("Датасет замеров пуст")

    for column in (*FEATURE_COLUMNS, TARGET_COLUMN):
        data[column] = pd.to_numeric(data[column], errors="raise")

    numeric_columns = [*FEATURE_COLUMNS, TARGET_COLUMN]
    if data[numeric_columns].isna().any().any():
        raise ValueError("В датасете есть пропущенные значения")
    if not data[numeric_columns].map(
        lambda value: math.isfinite(float(value))
    ).all().all():
        raise ValueError("В датасете есть нечисловые или бесконечные значения")
    if (data[list(FEATURE_COLUMNS)] < 0).any().any():
        raise ValueError("Число сущностей, атрибутов и связей не может быть отрицательным")
    if (data[TARGET_COLUMN] <= 0).any():
        raise ValueError("Время замера должно быть положительным")
    if data["diagram_id"].nunique() < 4:
        raise ValueError(
            "Для разделения обучения и проверки нужны замеры "
            "как минимум четырёх разных диаграмм"
        )

    features = data[list(FEATURE_COLUMNS)]
    target = data[TARGET_COLUMN]
    splitter = GroupShuffleSplit(
        n_splits=1,
        test_size=0.25,
        random_state=42,
    )
    train_indices, test_indices = next(
        splitter.split(features, target, groups=data["diagram_id"])
    )

    model = LinearRegression()
    model.fit(features.iloc[train_indices], target.iloc[train_indices])

    expected = target.iloc[test_indices]
    predicted = model.predict(features.iloc[test_indices])
    mae_ms = float(mean_absolute_error(expected, predicted))
    rmse_ms = float(mean_squared_error(expected, predicted) ** 0.5)

    model_file = Path(model_path)
    plot_file = Path(plot_path)
    model_file.parent.mkdir(parents=True, exist_ok=True)
    plot_file.parent.mkdir(parents=True, exist_ok=True)

    bundle = {
        "model": model,
        "features": list(FEATURE_COLUMNS),
        "mae_ms": mae_ms,
        "rmse_ms": rmse_ms,
        "training_ranges": {
            column: [
                float(features[column].min()),
                float(features[column].max()),
            ]
            for column in FEATURE_COLUMNS
        },
    }
    joblib.dump(bundle, model_file)

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    expected_values = expected.to_numpy()
    lower_bound = min(float(expected_values.min()), float(predicted.min()))
    upper_bound = max(float(expected_values.max()), float(predicted.max()))

    figure, axis = plt.subplots()
    axis.scatter(expected_values, predicted, alpha=0.8)
    axis.plot(
        [lower_bound, upper_bound],
        [lower_bound, upper_bound],
        linestyle="--",
        color="gray",
        label="Идеальный прогноз",
    )
    axis.set_xlabel("Фактическое время, мс")
    axis.set_ylabel("Предсказанное время, мс")
    axis.set_title("Фактическое и предсказанное время проверки")
    axis.legend()
    figure.tight_layout()
    figure.savefig(plot_file)
    plt.close(figure)

    return {
        "samples_count": len(data),
        "train_samples_count": len(train_indices),
        "test_samples_count": len(test_indices),
        "mae_ms": mae_ms,
        "rmse_ms": rmse_ms,
        "model_path": str(model_file),
        "plot_path": str(plot_file),
    }


def load_model_bundle(model_path: str | Path = DEFAULT_MODEL_PATH) -> dict[str, Any]:
    bundle = joblib.load(model_path)
    if not isinstance(bundle, dict) or not {
        "model",
        "features",
        "mae_ms",
        "rmse_ms",
        "training_ranges",
    }.issubset(bundle):
        raise ValueError("Файл модели имеет неверный формат")
    if bundle["features"] != list(FEATURE_COLUMNS):
        raise ValueError("Файл модели обучен на другом наборе признаков")
    return bundle


def predict_duration_ms(
    bundle: dict[str, Any],
    entities_count: int,
    attributes_count: int,
    relationships_count: int,
) -> float:
    values = {
        "entities_count": entities_count,
        "attributes_count": attributes_count,
        "relationships_count": relationships_count,
    }
    if any(value < 0 for value in values.values()):
        raise ValueError("Количество элементов не может быть отрицательным")

    prediction = float(
        bundle["model"].predict(pd.DataFrame([values]))[0]
    )
    if not math.isfinite(prediction) or prediction < 0:
        raise ValueError(
            "Модель вернула недопустимое время; проверьте данные и переобучите её"
        )
    return prediction


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Обучение цифрового двойника ER-валидации"
    )
    parser.add_argument("--data", type=Path, default=DEFAULT_DATASET_PATH)
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL_PATH)
    parser.add_argument("--plot", type=Path, default=DEFAULT_PLOT_PATH)
    args = parser.parse_args()

    metrics = train_model(args.data, args.model, args.plot)
    print(f"Замеров: {metrics['samples_count']}")
    print(f"MAE: {metrics['mae_ms']:.3f} мс")
    print(f"RMSE: {metrics['rmse_ms']:.3f} мс")
    print(f"Модель: {metrics['model_path']}")
    print(f"График: {metrics['plot_path']}")


if __name__ == "__main__":
    main()
