import argparse, time, pandas as pd, requests

FAULTS = {
    "fluid":  {"return_pct": 10},
    "clog":   {"pressure": 60},
    "stuck":  {"rop": 0.3, "torque": 420},
    "sensor": {"vibration": None},
    "tilt":   {"inclination": -83},
}

p = argparse.ArgumentParser()
p.add_argument("--url", default="http://127.0.0.1:8000")
p.add_argument("--hole", default="SD-P8-004")
p.add_argument("--delay", type=float, default=0.5, help="seconds between points")
p.add_argument("--fault", choices=FAULTS, help="inject a fault")
p.add_argument("--at", type=int, default=20, help="point where the fault starts")
a = p.parse_args()

df = pd.read_csv("clean_data.csv")
rows = df[df.hole == a.hole].drop(columns="litho").to_dict("records")
requests.post(a.url + "/reset", timeout=5).raise_for_status()

for i, row in enumerate(rows, 1):
    if a.fault and i >= a.at:
        row.update(FAULTS[a.fault])
    try:
        resp = requests.post(a.url + "/data", json=row, timeout=5)
        resp.raise_for_status()
        r = resp.json()
    except requests.RequestException as e:
        raise SystemExit(f"STOP: cannot reach the API ({e})")

    rock = f"{r['lithology']} ({r['confidence']:.0%})" if r["lithology"] else "no prediction"
    print(f"{i:3d} depth {row['depth']:5.1f} m  {r['status']:7s} {rock}")
    for e in r["errors"]:
        print("      -", e)
    time.sleep(a.delay)

print("Hole finished.")