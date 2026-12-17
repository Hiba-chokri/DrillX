import math, time, joblib, pandas as pd
from fastapi import FastAPI
from fastapi.responses import FileResponse

M = joblib.load("model.joblib")
app = FastAPI(title="DrillX live monitor")
state = {"stopped": False, "errors": [], "strange": 0}
STRANGE_LIMIT = 3


def check_rules(d):
    errors = []
    for c in M["features"]:
        v = d.get(c)
        if not isinstance(v, (int, float)) or not math.isfinite(v):
            errors.append(f"SENSOR ERROR: '{c}' is missing or not a number")
    if errors:
        return errors
    if d["return_pct"] < 40:
        errors.append(f"FLUID LOSS: return is {d['return_pct']}% (possible cavity or fracture)")
    if d["pressure"] > M["limits"]["pressure"][1]:
        errors.append(f"BLOCKAGE: injection pressure {d['pressure']} bar (bit may be clogged)")
    if d["rop"] < 1 and d["torque"] > 350:
        errors.append(f"STUCK TOOL RISK: advance {d['rop']} m/h with torque {d['torque']} N·m")
    incl = d.get("inclination")
    if incl is not None and abs(incl + 90) > 3:
        errors.append(f"DEVIATION: inclination is {incl}° (target -90°)")
    for c, (lo, hi) in M["limits"].items():
        if c != "pressure" and not lo <= d[c] <= hi:
            errors.append(f"OUT OF RANGE: {c} = {d[c]} (allowed {lo:.1f} to {hi:.1f})")
    return errors


@app.post("/data")
def receive(d: dict):
    errors = check_rules(d)
    litho, confidence = None, None
    if not errors:
        x = pd.DataFrame([{c: d[c] for c in M["features"]}])
        proba = M["clf"].predict_proba(x)[0]
        litho = str(M["clf"].classes_[proba.argmax()])
        confidence = round(float(proba.max()), 2)
        if M["iso"].score_samples(x)[0] < M["iso_threshold"]:
            errors = ["ANOMALY: unusual combination of values"]
    state["strange"] = state["strange"] + 1 if errors else 0
    status = "STOP" if state["strange"] >= STRANGE_LIMIT else "WARNING" if errors else "OK"
    return {"status": status, "errors": errors, "count": state["strange"],
            "lithology": litho, "confidence": confidence}


@app.post("/reset")
def reset():
    state["strange"] = 0
    return {"status": "OK"}


# ---- front end ----
@app.get("/")
def dashboard():
    return FileResponse("dashboard.html")


@app.get("/rows")
def rows():
    return pd.read_csv("clean_data.csv").drop(columns="litho").to_dict("records")
