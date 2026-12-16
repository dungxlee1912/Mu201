#!/usr/bin/env python3
"""Lấy tình trạng MU6014 (Hà Nội -> Thượng Hải) và MU201 (Thượng Hải -> London) từ Aviationstack,
cộng dồn vào data.json. Giữ toàn bộ lịch sử, không xoá ngày cũ.

Nguyên tắc:
- Biến môi trường ONLY (ví dụ "MU6014") chỉ lấy chuyến đó; để trống thì lấy cả hai.
- Mỗi lần chạy gọi API tối đa 1 lần cho mỗi chuyến (cách tra dự phòng chỉ dùng khi cách chính không có dữ liệu).
- Đếm số lần gọi trong tháng (db["quota"]) và dừng trước khi chạm hạn mức gói miễn phí (100/tháng).
- Gộp bản ghi mới vào bản ghi cũ: ô nào lần này API trả null thì giữ giá trị cũ, trạng thái không lùi
  (ví dụ đã "landed" thì không quay về "scheduled").
- Ghi kết quả lần chạy vào db["run"] để trang hiển thị khi có lỗi; luôn ghi data.json rồi mới báo lỗi
  (mã thoát 2) để GitHub vẫn gửi thư báo workflow lỗi.

Lưu ý về giờ: Aviationstack ghi giờ địa phương của từng sân bay nhưng gắn đuôi +00:00. Script giữ nguyên chuỗi,
trang web đọc phần ngày giờ như giờ địa phương.
"""
import datetime as dt
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

DATA = "data.json"
MONTHLY_LIMIT = 100          # hạn mức gói miễn phí
SAFETY_LIMIT = 95            # dừng gọi khi đã dùng chừng này lần trong tháng
FALLBACK_LIMIT = 60          # quá mức này thì thôi thử cách tra dự phòng, để chạy hằng ngày cả tháng vẫn dưới 95
# tên hiển thị -> các cách tra, thử lần lượt; cách đã thành công lần trước được thử trước
FLIGHTS = {
    "MU6014": [("flight_iata", "MU6014"), ("flight_icao", "CES6014")],
    "MU201": [("flight_iata", "MU201"), ("flight_icao", "CES201")],
}
RANK = {"scheduled": 0, "active": 1, "landed": 2, "diverted": 3, "incident": 3, "cancelled": 3}
SIDE_KEYS = ("airport", "iata", "terminal", "gate", "scheduled", "estimated", "actual", "delay")


def now_utc():
    return dt.datetime.now(dt.timezone.utc)


def load():
    try:
        with open(DATA, encoding="utf-8") as f:
            db = json.load(f)
    except FileNotFoundError:
        db = {}
    except json.JSONDecodeError as e:
        sys.exit(f"data.json hỏng, không ghi đè: {e}")
    fl = db.get("flights", {})
    if fl and all(k[:2] == "20" for k in fl):  # cấu trúc rất cũ (chỉ MU201)
        fl = {"MU201": fl}
    db["flights"] = fl
    return db


def call(key, param, code):
    """Gọi API, trả về (json, None) hoặc (None, thông báo lỗi). Thử HTTPS trước, HTTP sau (gói miễn phí)."""
    q = urllib.parse.urlencode({"access_key": key, param: code})
    last = None
    for scheme in ("https", "http"):
        url = f"{scheme}://api.aviationstack.com/v1/flights?{q}"
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                return json.load(r), None
        except urllib.error.HTTPError as e:
            try:
                body = json.load(e)
                if "error" in body:
                    return body, None
            except Exception:
                pass
            last = f"HTTP {e.code}"
        except Exception as e:  # mạng, hết thời gian, JSON lỗi
            last = type(e).__name__ + ": " + str(e)[:120]
    return None, last


def pick(side):
    side = side or {}
    return {k: side.get(k) for k in SIDE_KEYS}


def merge_side(old, new):
    out = dict(old or {})
    for k, v in new.items():
        if v is not None or k not in out:
            out[k] = v
    return out


def merge(old, rec):
    if not old:
        return rec
    st_old, st_new = old.get("status"), rec.get("status")
    status = st_new
    if st_old and st_new and RANK.get(st_new, 0) < RANK.get(st_old, 0):
        status = st_old  # không cho trạng thái lùi
    elif not st_new:
        status = st_old
    return {
        "status": status,
        "dep": merge_side(old.get("dep"), rec["dep"]),
        "arr": merge_side(old.get("arr"), rec["arr"]),
    }


def main():
    key = os.environ.get("AVIATIONSTACK_KEY")
    db = load()
    fl = db["flights"]
    use = db.get("use", {})
    month = now_utc().strftime("%Y-%m")
    quota = db.get("quota") or {}
    if quota.get("month") != month:
        quota = {"month": month, "calls": 0}
    run = {"at": now_utc().isoformat(timespec="seconds").replace("+00:00", "Z"), "ok": [], "errors": []}

    if not key:
        run["errors"].append("Thiếu secret AVIATIONSTACK_KEY")
    only = [x.strip() for x in os.environ.get("ONLY", "").split(",") if x.strip()]
    for name, methods in FLIGHTS.items():
        if not key:
            break
        if only and name not in only:
            continue
        order = sorted(methods, key=lambda m: m[0] != use.get(name))
        got = None
        for i, (param, code) in enumerate(order):
            if i and quota["calls"] >= FALLBACK_LIMIT:
                print(name, ": bỏ qua cách tra dự phòng để giữ hạn mức tháng")
                break
            if quota["calls"] >= SAFETY_LIMIT:
                run["errors"].append(f"{name}: đã gọi {quota['calls']}/{MONTHLY_LIMIT} lần trong tháng, tạm dừng để không vượt hạn mức")
                break
            res, err = call(key, param, code)
            quota["calls"] += 1
            if err:
                run["errors"].append(f"{name}: lỗi kết nối ({err})")
                continue
            if "error" in res:
                e = res["error"]
                run["errors"].append(f"{name}: API báo lỗi {e.get('code', '')} {e.get('message', '')}".strip())
                break  # lỗi khoá/hạn mức: thử cách khác cũng vô ích
            if res.get("data"):
                got = (param, res["data"])
                break
            print(name, param, code, ": không có dữ liệu")
        if not got:
            if not any(x.startswith(name + ":") for x in run["errors"]):
                run["errors"].append(f"{name}: API không trả dữ liệu")
            continue
        use[name] = got[0]
        d = fl.setdefault(name, {})
        n = 0
        for e in got[1]:
            fd = e.get("flight_date")
            if not fd:
                continue
            rec = {"status": e.get("flight_status"), "dep": pick(e.get("departure")), "arr": pick(e.get("arrival"))}
            d[fd] = merge(d.get(fd), rec)
            n += 1
        run["ok"].append(name)
        print(f"{name}: {n} bản ghi (cách tra {got[0]})")

    db["flights"] = {n: dict(sorted(v.items())) for n, v in fl.items()}
    db["use"] = use
    db["quota"] = quota
    db["run"] = run
    if run["ok"]:
        db["updated"] = run["at"]
    with open(DATA, "w", encoding="utf-8") as f:
        json.dump(db, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.write("\n")
    print(f"Đã gọi API {quota['calls']}/{MONTHLY_LIMIT} lần trong tháng {month}")
    for e in run["errors"]:
        print("LỖI:", e)
    if run["errors"]:
        sys.exit(2)


if __name__ == "__main__":
    main()
