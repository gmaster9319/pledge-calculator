"""抓取臺灣證券交易所發行量加權股價指數最新收盤，寫入 data/taiex.json。

只在資料有變動時才改寫檔案。全部來源都失敗時以非零狀態結束，
讓 GitHub Actions 顯示失敗並寄信通知，舊資料保持不動。
"""
import datetime
import json
import os
import sys
import urllib.request

TZ = datetime.timezone(datetime.timedelta(hours=8))
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
}
OUT = os.path.join(os.path.dirname(__file__), "..", "data", "taiex.json")


def get_json(url):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def num(s):
    return float(str(s).replace(",", "").replace("+", "").strip())


def roc_to_iso(s):
    s = str(s).strip()
    if "/" in s:
        y, m, d = s.split("/")
    else:
        y, m, d = s[:-4], s[-4:-2], s[-2:]
    return f"{int(y) + 1911:04d}-{int(m):02d}-{int(d):02d}"


def from_fmtqik():
    now = datetime.datetime.now(TZ)
    first = now.replace(day=1)
    prev = (first - datetime.timedelta(days=1)).replace(day=1)
    urls = [
        "https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?response=json",
        f"https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?response=json&date={prev:%Y%m%d}",
    ]
    for url in urls:
        try:
            j = get_json(url)
            if j.get("stat") != "OK" or not j.get("data"):
                continue
            row = j["data"][-1]
            close, change = num(row[4]), num(row[5])
            return {"date": roc_to_iso(row[0]), "close": close, "change": change, "source": "臺灣證券交易所 每日市場成交資訊"}
        except Exception as e:  # noqa: BLE001
            print(f"[WARN] FMTQIK failed ({url}): {e}")
    return None


def from_openapi():
    try:
        rows = get_json("https://openapi.twse.com.tw/v1/exchangeReport/MI_INDEX")
        for row in rows:
            if str(row.get("指數", "")).strip() == "發行量加權股價指數":
                close = num(row["收盤指數"])
                pts = num(row.get("漲跌點數", 0) or 0)
                sign = -1 if str(row.get("漲跌", "")).strip() == "-" else 1
                return {"date": roc_to_iso(row["日期"]), "close": close, "change": sign * abs(pts), "source": "臺灣證券交易所 OpenAPI"}
    except Exception as e:  # noqa: BLE001
        print(f"[WARN] OpenAPI MI_INDEX failed: {e}")
    return None


def main():
    data = from_fmtqik() or from_openapi()
    if not data:
        print("[ERROR] 所有資料來源都失敗，保留舊資料")
        sys.exit(1)

    today = datetime.datetime.now(TZ).date().isoformat()
    if not (1000 < data["close"] < 500000) or data["date"] > today:
        print(f"[ERROR] 資料看起來不合理：{data}")
        sys.exit(1)

    prev_close = data["close"] - data["change"]
    data["change_pct"] = round(data["change"] / prev_close * 100, 2) if prev_close else 0
    data["close"] = round(data["close"], 2)
    data["change"] = round(data["change"], 2)

    try:
        with open(OUT, encoding="utf-8") as f:
            old = json.load(f)
    except Exception:  # noqa: BLE001
        old = {}

    if old.get("date") == data["date"] and old.get("close") == data["close"]:
        print(f"[OK] 沒有變動：{data['date']} {data['close']}")
        return

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"[OK] 已更新：{data}")


if __name__ == "__main__":
    main()
