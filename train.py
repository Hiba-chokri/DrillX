import sys, joblib, pandas as pd
from sklearn.ensemble import RandomForestClassifier, IsolationForest
from sklearn.metrics import accuracy_score, classification_report

# Excel name -> short name. Every column not listed here is removed.
COLS = {
    "Sondage": "hole", "De (m)": "depth", "Lithologie (log géologue)": "litho",
    "Vitesse d'avancement (m/h)": "rop", "Rotation (tr/min)": "rpm",
    "Poussée sur l'outil (kN)": "thrust", "Couple (N·m)": "torque",
    "Débit d'injection (L/min)": "flow", "Pression d'injection (bar)": "pressure",
    "Retour de fluide (%)": "return_pct", "Vibrations (g RMS)": "vibration",
    "Carburant (L/h)": "fuel", "Inclinaison (°)": "inclination",
}
FEATURES = ["rop", "rpm", "thrust", "torque", "flow", "pressure",
            "return_pct", "vibration", "fuel"]
TEST_HOLE = "SD-P8-004"   # never seen in training: used as the "live" hole

path = "data.xlsx"
df = pd.read_excel(path, sheet_name=0)[list(COLS)].rename(columns=COLS).dropna()
df.to_csv("clean_data.csv", index=False)

train, test = df[df.hole != TEST_HOLE], df[df.hole == TEST_HOLE]

clf = RandomForestClassifier(n_estimators=300, random_state=42, class_weight="balanced")
clf.fit(train[FEATURES], train.litho)
pred = clf.predict(test[FEATURES])
print(f"Lithology accuracy on unseen hole {TEST_HOLE}: {accuracy_score(test.litho, pred):.1%}")

iso = IsolationForest(n_estimators=300, random_state=42).fit(train[FEATURES])
# flag only points clearly stranger than anything usual in training
iso_threshold = float(pd.Series(iso.score_samples(train[FEATURES])).quantile(0.005))

limits = {}
for c in FEATURES:
    lo, hi = train[c].min(), train[c].max()
    margin = 0.25 * (hi - lo)
    limits[c] = (float(max(0, lo - margin)), float(hi + margin))

joblib.dump(dict(clf=clf, iso=iso, iso_threshold=iso_threshold,
                 limits=limits, features=FEATURES), "model.joblib")
print("Saved model.joblib and clean_data.csv")