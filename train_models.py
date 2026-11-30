import argparse
from pathlib import Path

import joblib
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.metrics import accuracy_score, precision_recall_fscore_support, confusion_matrix
from sklearn.neighbors import KNeighborsClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.model_selection import train_test_split
from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import RandomForestClassifier


CATEGORIES = [
    "Excellent Performance",
    "Good Performance",
    "Average Performance",
    "Needs Improvement",
    "At Academic Risk",
]


def train(data_path: str, model_path: str):
    df = pd.read_csv(data_path)
    target = "performance_category"
    if target not in df.columns:
        raise ValueError(f"Dataset must contain a '{target}' column")

    X = df.drop(columns=[target] + [column for column in ("student_id", "student_name") if column in df.columns])
    y = df[target]

    numeric_features = X.select_dtypes(include=["number"]).columns.tolist()
    categorical_features = X.select_dtypes(exclude=["number"]).columns.tolist()

    numeric_transformer = Pipeline([
        ("imputer", SimpleImputer(strategy="median")),
        ("scaler", StandardScaler()),
    ])
    categorical_transformer = Pipeline([
        ("imputer", SimpleImputer(strategy="most_frequent")),
        ("encoder", OneHotEncoder(handle_unknown="ignore")),
    ])

    preprocessor = ColumnTransformer([
        ("numeric", numeric_transformer, numeric_features),
        ("categorical", categorical_transformer, categorical_features),
    ])

    models = {
        "Decision Tree": DecisionTreeClassifier(random_state=42, max_depth=8),
        "Random Forest": RandomForestClassifier(n_estimators=180, random_state=42, max_depth=12),
        "KNN": KNeighborsClassifier(n_neighbors=7),
    }

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.25, random_state=42, stratify=y
    )

    results = {}
    fitted = {}
    for name, classifier in models.items():
        pipeline = Pipeline([
            ("preprocessor", preprocessor),
            ("classifier", classifier),
        ])
        pipeline.fit(X_train, y_train)
        predictions = pipeline.predict(X_test)
        precision, recall, f1, _ = precision_recall_fscore_support(
            y_test, predictions, average="weighted", zero_division=0
        )
        results[name] = {
            "accuracy": round(float(accuracy_score(y_test, predictions)), 4),
            "precision": round(float(precision), 4),
            "recall": round(float(recall), 4),
            "f1_score": round(float(f1), 4),
            "confusion_matrix": confusion_matrix(
                y_test, predictions, labels=CATEGORIES
            ).tolist(),
            "labels": CATEGORIES,
        }
        fitted[name] = pipeline

    best_name = max(results, key=lambda name: results[name]["f1_score"])
    best_model = fitted[best_name]
    model_file = Path(model_path)
    model_file.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({
        "model": best_model,
        "selected_model": best_name,
        "metrics": {
            "comparison": results,
            "selected_model": best_name,
            "test_size": len(X_test),
        },
    }, model_file)

    return best_name, results


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", default="data/student_data.csv")
    parser.add_argument("--model", default="models/student_model.joblib")
    args = parser.parse_args()
    selected, metrics = train(args.data, args.model)
    print(f"Selected model: {selected}")
    for model_name, values in metrics.items():
        print(model_name, values)
