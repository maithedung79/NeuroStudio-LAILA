"""Tabular inference shared by the worker and standalone Python exports."""

import json
import math
from pathlib import Path

# Version 1 used pandas' numeric predicate, which also accepts boolean columns.
FEATURE_DTYPES_VERSION = 2


class NumericRangeError(ValueError):
    """The input or output cannot be represented by the model's numeric type."""


def example_rows(features, dtypes):
    """Build a standalone example from the schema alone, including for legacy exports."""
    return [
        {
            name: {"categorical": "example", "boolean": False}.get(dtypes.get(name), 0.125)
            for name in features
        }
    ]


def categorical_booleans(frame):
    """SimpleImputer expects categorical booleans as objects, not a bool array."""
    columns = frame.select_dtypes(include="bool").columns
    return frame.astype(dict.fromkeys(columns, object)) if len(columns) else frame


def feature_dtypes(frame):
    """Match sklearn_model's column selection while retaining boolean semantics."""
    import pandas as pd

    numeric = set(frame.select_dtypes(include="number").columns)
    return {
        name: "numeric" if name in numeric else (
            "boolean" if pd.api.types.infer_dtype(frame[name], skipna=True) == "boolean"
            else "categorical"
        )
        for name in frame
    }


def infer_feature_dtypes(model):
    """Recover column types from a fitted preprocessing pipeline."""
    import pandas as pd

    dtypes = {}
    if "preprocess" in getattr(model, "named_steps", {}):
        for name, _, cols in getattr(
            model.named_steps["preprocess"], "transformers_", []
        ):
            for c in cols:
                dtypes[c] = "numeric" if name == "numeric" else "categorical"
        for column, values in fitted_categories(model):
            if pd.api.types.infer_dtype(values, skipna=True) == "boolean":
                dtypes[column] = "boolean"
    return dtypes


def needs_dtype_recovery(manifest):
    # Older versions also called nullable boolean columns categorical.
    return (
        not manifest.get("feature_dtypes")
        or manifest.get("feature_dtypes_version", 1) < FEATURE_DTYPES_VERSION
    )


def validate_row(row, expected, dtypes, index=None):
    # The CSV reader tracks physical line numbers, including multiline cells.
    location = f" ở mẫu #{index}" if index is not None else ""
    missing = [col for col in expected if col not in row]
    if missing:
        raise ValueError(
            f"INFERENCE_MISSING_COLUMN: Thiếu cột bắt buộc ({', '.join(missing)}){location}. Hãy bổ sung đủ cột và thử lại."
        )
    item = {}
    for col in expected:
        val = row[col]
        if isinstance(val, (dict, list)):
            raise ValueError(
                f"INFERENCE_INVALID_TYPE: Cột '{col}'{location} cần giá trị đơn."
            )
        if dtypes.get(col) == "boolean":
            if isinstance(val, str):
                val = val.strip().lower()
            if val in (True, "true", "1"):
                item[col] = True
            elif val in (False, "false", "0"):
                item[col] = False
            else:
                raise ValueError(
                    f"INFERENCE_INVALID_TYPE: Cột '{col}'{location} cần true hoặc false."
                )
        elif dtypes.get(col) != "numeric":
            item[col] = val
        elif val is None or val == "":
            item[col] = float("nan")
        elif isinstance(val, bool):
            raise ValueError(
                f"INFERENCE_INVALID_TYPE: Cột số '{col}'{location} không nhận giá trị boolean."
            )
        else:
            try:
                num = float(val)
            except (TypeError, ValueError, OverflowError) as e:
                raise ValueError(
                    f"INFERENCE_INVALID_TYPE: Cột '{col}'{location} cần giá trị số hợp lệ. Hãy sửa trường '{col}' và thử lại."
                ) from e
            if not math.isfinite(num):
                raise ValueError(
                    f"INFERENCE_INVALID_TYPE: Cột '{col}'{location} phải là số hữu hạn."
                )
            item[col] = num
    return item


def validate_rows(rows, expected, dtypes):
    if isinstance(rows, dict):
        rows = [rows]
    if not isinstance(rows, list) or not rows:
        raise ValueError("INFERENCE_INPUT: Cần một đối tượng hoặc mảng mẫu không rỗng.")
    for index, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            raise ValueError(f"INFERENCE_INPUT: Mẫu #{index} phải là đối tượng JSON.")
    return [validate_row(row, expected, dtypes, i) for i, row in enumerate(rows, 1)]


def fitted_categories(model, *, strict_only=False):
    """Associate each encoder vocabulary with its input column."""
    preprocessor = model.named_steps["preprocess"]
    for name, pipeline, columns in preprocessor.transformers_:
        if name != "categorical":
            continue
        encoder = pipeline.named_steps["encode"]
        if strict_only and encoder.handle_unknown != "error":
            continue
        if "impute" in pipeline.named_steps:
            # SimpleImputer can drop a column that was empty throughout training.
            columns = pipeline.named_steps["impute"].get_feature_names_out(columns)
        yield from zip(columns, encoder.categories_, strict=True)


def class_probabilities(model, frame, labels):
    """Return one column per manifest label, including classes absent from train."""
    import numpy as np

    scores = model.predict_proba(frame)
    # LabelEncoder fits on the whole dataset. predict_proba only includes
    # classes seen by the estimator, in the order of its classes_ attribute.
    classes = np.asarray(model.classes_)
    if np.array_equal(classes, np.arange(len(labels))):
        return scores
    if (
        classes.dtype.kind not in "iu"
        or classes.shape != (scores.shape[1],)
        or np.any(classes < 0)
        or np.any(classes >= len(labels))
        or len(np.unique(classes)) != len(classes)
    ):
        raise ValueError("INFERENCE_CLASSES: Các lớp của mô hình không khớp với nhãn.")
    aligned = np.zeros((len(scores), len(labels)), dtype=scores.dtype)
    aligned[:, classes] = scores
    return aligned


def predict(model, frame, labels, regression):
    frame = categorical_booleans(frame)
    decisions = model.predict(frame)
    if regression:
        return [{"value": float(value)} for value in decisions]
    # Use the same decision rule as validation and holdout. In particular,
    # SVC's calibrated probabilities need not rank its winning class first.
    scores = class_probabilities(model, frame, labels)
    return [
        {"label": labels[int(label)], "scores": [float(x) for x in row]}
        for label, row in zip(decisions, scores, strict=True)
    ]


def _predict_chunk(frame, predict_frame, regression):
    """Keep the vectorized path unless the estimator rejects a numeric range."""
    try:
        predictions = predict_frame(frame)
    except ValueError as exc:
        # A finite CSV number can overflow after scaling or a tree's float32
        # conversion. Split only known range errors, never arbitrary model
        # failures. The API bounds the initial chunk at 128 rows.
        if not isinstance(exc, NumericRangeError) and "contains infinity or a value too large for dtype" not in str(exc):
            raise
        if len(frame) == 1:
            return [{"error": "INFERENCE_NUMERIC_RANGE"}]
        middle = len(frame) // 2
        return _predict_chunk(frame.iloc[:middle], predict_frame, regression) + _predict_chunk(
            frame.iloc[middle:], predict_frame, regression
        )
    for index, result in enumerate(predictions):
        values = [result["value"]] if regression else result["scores"]
        if not all(math.isfinite(value) for value in values):
            predictions[index] = {"error": "INFERENCE_NUMERIC_RANGE"}
    return predictions


def predict_rows(model, rows, expected, dtypes, predict_frame, *, regression=False):
    """Validate each row and preserve its position in the original CSV chunk."""
    import pandas as pd

    known = {name: set(values) for name, values in fitted_categories(model, strict_only=True)}
    results = []
    valid = []
    for row in rows:
        try:
            item = validate_row(row, expected, dtypes)
        except ValueError as exc:
            results.append({"error": str(exc)})
            continue
        unknown = next(
            (name for name, values in known.items() if item[name] not in values), None
        )
        if unknown is not None:
            results.append({"error": "INFERENCE_UNKNOWN_CATEGORY", "column": unknown})
        else:
            valid.append(item)
            results.append(None)
    if not valid:
        return results
    # A model or infrastructure error must still fail the job.
    predictions = _predict_chunk(
        pd.DataFrame(valid, columns=expected), predict_frame, regression
    )
    positions = (i for i, result in enumerate(results) if result is None)
    for i, prediction in zip(positions, predictions, strict=True):
        results[i] = prediction
    return results


def predict_batch(model, rows, expected, dtypes, labels, regression):
    return predict_rows(
        model, rows, expected, dtypes,
        lambda frame: predict(model, frame, labels, regression),
        regression=regression,
    )


def inference(out, sample=None, *, row_errors=False):
    import joblib
    import pandas as pd

    out = Path(out)
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    model = joblib.load(out / "pipeline.joblib")
    expected = manifest["features"]
    # Older manifests classified boolean columns as numeric even though the
    # fitted encoder stores actual booleans.
    dtypes = manifest.get("feature_dtypes") or {}
    if needs_dtype_recovery(manifest):
        dtypes = {**dtypes, **infer_feature_dtypes(model)}
    labels = manifest["labels"]
    task = manifest.get("task")
    if task is None:
        task = json.loads((out / "config.json").read_text(encoding="utf-8")).get("task")
    regression = task == "regression"
    if row_errors:
        return predict_batch(model, sample, expected, dtypes, labels, regression)
    if sample is None:
        # Resolve the demo in memory. Never write learned categories to sample.json
        # or silently replace an unknown category supplied by a user.
        sample = example_rows(expected, dtypes)
        for name, values in fitted_categories(model, strict_only=True):
            sample[0][name] = values[0]
    cleaned = validate_rows(sample, expected, dtypes)
    return predict(model, pd.DataFrame(cleaned, columns=expected), labels, regression)
