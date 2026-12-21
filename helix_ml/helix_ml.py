"""HELIX - dự báo lượng vải (ĐỒ ÁN MÔN HỌC, DỮ LIỆU GIẢ LẬP)
Chay:  pip install pandas scikit-learn
       python helix_ml.py
"""
import html
import numpy as np, pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.pipeline import make_pipeline
from sklearn.linear_model import Ridge
from sklearn.ensemble import RandomForestRegressor

rng = np.random.default_rng(42)
SEASONS = ["24SS", "24FW", "25SS", "25FW", "26SS", "26FW"]
NEXT = "27SS"
STYLES = {"H038": 0.30, "H051": 0.27}              # cons goc (kg/ao)
COLORS = ["Off White", "Black", "Navy", "Grey HTR"]
SUPPLIERS = ["NCC-A", "NCC-B", "NCC-C"]
CAT = ["style", "color", "supplier"]
NUM = ["qty", "plan_cons", "plan_loss"]

def make_orders(season, n):
    d = pd.DataFrame({"season": season, "style": rng.choice(list(STYLES), n),
                      "color": rng.choice(COLORS, n), "supplier": rng.choice(SUPPLIERS, n),
                      "qty": rng.integers(500, 8000, n)})
    d["plan_cons"] = (d["style"].map(STYLES) * rng.normal(1, .03, n)).round(4)
    d["plan_loss"] = rng.choice([0.02, 0.03], n)
    d["plan_kg"] = d.qty * d.plan_cons * (1 + d.plan_loss)
    # quy luat GIA DINH: NCC-C hao hon, mau dam hao hon, don nho hao hon
    ratio = (1 + 0.05 * (d.supplier == "NCC-C") + 0.02 * d.color.isin(["Black", "Navy"])
             + 0.06 * np.exp(-d.qty / 1500) + rng.normal(0, .015, n))
    d["actual_kg"] = d.plan_kg * ratio
    return d

history = pd.concat([make_orders(s, 150) for s in SEASONS], ignore_index=True)
history["ratio"] = history.actual_kg / history.plan_kg
upcoming = make_orders(NEXT, 60).drop(columns="actual_kg")

def model(est):
    pre = ColumnTransformer([("c", OneHotEncoder(handle_unknown="ignore"), CAT),
                             ("n", StandardScaler(), NUM)])
    return make_pipeline(pre, est)

MODELS = {"Theo kế hoạch (không ML)": None,
          "Trung bình lịch sử (không ML)": "mean",
          "Hồi quy Ridge": model(Ridge()),
          "Random Forest": model(RandomForestRegressor(n_estimators=300, min_samples_leaf=5, random_state=1))}

def predict(name, train, test):
    m = MODELS[name]
    if m is None:
        return test.plan_kg.to_numpy()
    if isinstance(m, str):
        return (test.plan_kg * train.ratio.mean()).to_numpy()
    m.fit(train[CAT + NUM], train.ratio)
    return test.plan_kg.to_numpy() * m.predict(test[CAT + NUM])

def split(season):   # huan luyen bang cac mua TRUOC do
    i = SEASONS.index(season)
    return history[history.season.isin(SEASONS[:i])], history[history.season == season]

def mape(y, p):
    return float(np.mean(np.abs(y - p) / y) * 100)

# 25FW, 26SS: chon mo hinh.  26FW: kiem tra cuoi cung
val = {n: np.mean([mape(split(s)[1].actual_kg, predict(n, *split(s))) for s in ["25FW", "26SS"]]) for n in MODELS}
best = min(val, key=val.get)
train, test = split("26FW")
scores = pd.DataFrame({"Mô hình": list(MODELS), "Sai số chọn mô hình (%)": [val[n] for n in MODELS],
                       "Sai số kiểm tra 26FW (%)": [mape(test.actual_kg, predict(n, train, test)) for n in MODELS]}).round(2)
resid = test.actual_kg.to_numpy() / predict(best, train, test)
margin = max(float(np.quantile(resid, .9)) - 1, 0)

upcoming["forecast_kg"] = predict(best, history, upcoming)
plan = upcoming.groupby(["style", "color"], as_index=False)[["plan_kg", "forecast_kg"]].sum()
plan["stock_kg"] = (plan.forecast_kg * rng.uniform(.3, 1.3, len(plan))).round()   # ton kho GIA DINH
plan["safe_kg"] = plan.forecast_kg * (1 + margin)

def advice(r):
    if r.stock_kg < r.forecast_kg:
        return f"THIẾU: đặt thêm khoảng {r.safe_kg - r.stock_kg:,.0f} kg (đã gồm dự phòng)"
    if r.stock_kg < r.safe_kg:
        return f"SÁT NGƯỠNG: cân nhắc đặt thêm {r.safe_kg - r.stock_kg:,.0f} kg"
    return f"ĐỦ: dư khoảng {r.stock_kg - r.forecast_kg:,.0f} kg, chưa cần đặt"
plan["goi_y"] = plan.apply(advice, axis=1)
plan = plan.loc[(plan.stock_kg - plan.safe_kg).sort_values().index].round(0)   # thieu nhieu nhat len dau

history.to_csv("history_gia_lap.csv", index=False)
plan.to_csv("du_bao_27SS.csv", index=False, encoding="utf-8-sig")

view = plan.rename(columns={"style": "Mã hàng", "color": "Màu", "plan_kg": "Kế hoạch (kg)",
                            "forecast_kg": "Dự báo (kg)", "stock_kg": "Tồn (kg)",
                            "safe_kg": "Mức an toàn (kg)", "goi_y": "Gợi ý"})
page = f"""<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>HELIX dự báo 27SS</title>
<style>body{{font:15px system-ui;margin:24px}}table{{border-collapse:collapse}}td,th{{border:1px solid #ccc;padding:6px 10px}}.w{{overflow:auto}}</style>
<h1>Dự báo vải mùa {NEXT}</h1>
<p><b>Dữ liệu giả lập, chỉ dùng cho đồ án môn học.</b></p>
<p>Tổng kế hoạch: {plan.plan_kg.sum():,.0f} kg. Tổng dự báo: {plan.forecast_kg.sum():,.0f} kg.
Mô hình: {html.escape(best)}. Dự phòng: {margin:.1%}.</p>
<div class="w">{view.to_html(index=False, float_format=lambda x: f"{x:,.0f}")}</div>
<h2>Đánh giá mô hình (sai số càng thấp càng tốt)</h2><div class="w">{scores.to_html(index=False)}</div>"""
open("bao_cao.html", "w", encoding="utf-8").write(page)
import json
json.dump({"model": best, "margin": margin, "rows": plan.to_dict("records")}, open("forecast.json", "w", encoding="utf-8"), ensure_ascii=False)
print(scores.to_string(index=False)); print("Chon:", best, "| du phong:", f"{margin:.1%}")
print(plan[["style", "color", "forecast_kg", "stock_kg", "goi_y"]].to_string(index=False))
