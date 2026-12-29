import os
import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.compose import ColumnTransformer

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_OUT = os.path.join(BASE_DIR, "priority_model.joblib")

DISASTER_TYPES = ["Flood", "Landslide", "Fire", "Cyclone", "Building Collapse", "SOS"]


def generate_dataset(n_samples: int = 1200, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    disaster_type = rng.choice(DISASTER_TYPES, size=n_samples)
    people_trapped = rng.integers(0, 35, size=n_samples)
    injuries_reported = rng.integers(0, 2, size=n_samples)

    labels = []
    for d_type, trapped, injured in zip(disaster_type, people_trapped, injuries_reported):
        score = 0
        if d_type in ("Landslide", "Building Collapse", "SOS"):
            score += 2
        elif d_type in ("Flood", "Fire", "Cyclone"):
            score += 1

        if trapped >= 8:
            score += 3
        elif trapped >= 2:
            score += 1

        if injured == 1:
            score += 2

        if score >= 4:
            labels.append("High")
        elif score >= 2:
            labels.append("Medium")
        else:
            labels.append("Low")

    return pd.DataFrame(
        {
            "disaster_type": disaster_type,
            "people_trapped": people_trapped,
            "injuries_reported": injuries_reported,
            "priority": labels,
        }
    )


def main():
    df = generate_dataset()
    X = df[["disaster_type", "people_trapped", "injuries_reported"]]
    y = df["priority"]

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    preprocessor = ColumnTransformer(
        transformers=[
            ("cat", OneHotEncoder(handle_unknown="ignore"), ["disaster_type"]),
            ("num", StandardScaler(), ["people_trapped", "injuries_reported"]),
        ]
    )

    candidates = {
        "LogisticRegression": LogisticRegression(max_iter=1000),
        "RandomForest": RandomForestClassifier(n_estimators=150, random_state=42),
        "GradientBoosting": GradientBoostingClassifier(random_state=42),
    }

    best_name = None
    best_pipe = None
    best_acc = -1.0

    for name, clf in candidates.items():
        pipe = Pipeline([("prep", preprocessor), ("clf", clf)])
        pipe.fit(X_train, y_train)
        preds = pipe.predict(X_test)
        acc = accuracy_score(y_test, preds)
        print(f"[{name}] Accuracy: {acc:.4f}")
        if acc > best_acc:
            best_acc = acc
            best_name = name
            best_pipe = pipe

    print(f"\nSelected best model: {best_name} (Accuracy: {best_acc:.4f})")
    final_preds = best_pipe.predict(X_test)
    print(classification_report(y_test, final_preds))

    joblib.dump(best_pipe, MODEL_OUT)
    print(f"Saved model to {MODEL_OUT}")


if __name__ == "__main__":
    main()