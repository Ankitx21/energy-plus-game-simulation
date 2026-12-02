"""O8: export what the browser needs from Python into two static files (no server-side code at all).

  web/model.bin   all network weights, float32, one after another
  web/model.json  where each array sits in model.bin, the scalers, feature names, system layer, Bengaluru weather

    python office/o8_tool/export.py
"""
import json
import pickle
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent
OFFICE = HERE.parent
sys.path.insert(0, str(OFFICE / "o6_train"))
sys.path.insert(0, str(OFFICE / "o3_full_model"))
sys.path.insert(0, str(OFFICE / "o2_geometry"))
from system_layer import T_OUT  # noqa: E402

WEB = HERE / "web"

if __name__ == "__main__":
    m = pickle.load(open(OFFICE / "o6_train" / "models" / "pieces_model.pkl", "rb"))
    chunks, offset = [], 0

    def put(a):
        global offset
        a = np.ascontiguousarray(a, dtype=np.float32)
        chunks.append(a.tobytes())
        ref = {"offset": offset, "shape": list(a.shape)}
        offset += a.size
        return ref

    def net(md):
        n = md["net"]
        assert n.activation == "relu" and n.out_activation_ == "identity"
        return {"log": md["log"], "x_mean": md["sx"].mean_.tolist(), "x_scale": md["sx"].scale_.tolist(),
                "y_mean": md["sy"].mean_.tolist(), "y_scale": md["sy"].scale_.tolist(),
                "layers": [{"W": put(W), "b": put(b)} for W, b in zip(n.coefs_, n.intercepts_)]}

    meta = {"features": m["features"], "totals": [net(x) for x in m["totals"]], "shape": [net(x) for x in m["shape"]],
            "system_layer": json.loads((OFFICE / "o6_train" / "system_layer.json").read_text())["coefficients"],
            "t_out": T_OUT.round(3).tolist()}
    WEB.mkdir(exist_ok=True)
    (WEB / "model.bin").write_bytes(b"".join(chunks))
    (WEB / "model.json").write_text(json.dumps(meta))
    print(f"model.bin {offset * 4 / 1e6:.1f} MB, model.json {(WEB / 'model.json').stat().st_size / 1e3:.0f} kB")
