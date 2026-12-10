"""네이버 블로그 공개 방문자수를 모아 data.json 을 만드는 스크립트

- 로그인 없이 공개 방문자 카운터만 읽습니다
- 네이버는 최근 5일치만 주므로 매일 실행해서 history 에 쌓아 둡니다
- 오늘(진행 중인 날) 숫자도 포함해서 30분마다 갱신합니다
"""
import json
import os
import re
import urllib.request
from datetime import datetime, timedelta, timezone

BLOGS = [
    {"id": "gavis_", "name": "GAVIS"},
    {"id": "ballog365", "name": "하루한팁"},
    {"id": "sportrend", "name": "생활한끗"},
]
URL = "https://blog.naver.com/NVisitorgp4Ajax.naver?blogId={}"
DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data.json")
KST = timezone(timedelta(hours=9))
KEEP_DAYS = 120  # history 에 남길 기간


def fetch(blog_id):
    req = urllib.request.Request(
        URL.format(blog_id),
        headers={"User-Agent": "Mozilla/5.0", "Referer": f"https://blog.naver.com/{blog_id}"},
    )
    with urllib.request.urlopen(req, timeout=20) as r:
        xml = r.read().decode("utf-8", "replace")
    out = {}
    for d, n in re.findall(r'id="(\d{8})"\s+cnt="(\d+)"', xml):
        out[f"{d[:4]}-{d[4:6]}-{d[6:]}"] = int(n)
    if not out:
        raise RuntimeError(f"{blog_id}: 방문자 데이터를 찾지 못했어요")
    return out


def main():
    try:
        with open(DATA, encoding="utf-8") as f:
            data = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        data = {}

    history = data.get("history", {})
    today = datetime.now(KST).date()
    errors = []

    for b in BLOGS:
        h = history.setdefault(b["id"], {})
        try:
            h.update(fetch(b["id"]))
        except Exception as e:  # 한 블로그가 실패해도 나머지는 계속
            errors.append(str(e))
        cutoff = (today - timedelta(days=KEEP_DAYS)).isoformat()
        history[b["id"]] = {d: n for d, n in sorted(h.items()) if d >= cutoff}

    # 대시보드용: 오늘 포함 최근 7일 (마지막 날 = 오늘, 진행 중)
    days = [(today - timedelta(days=i)).isoformat() for i in range(6, -1, -1)]
    data["today"] = today.isoformat()
    data["blogs"] = [
        {"id": b["id"], "name": b["name"],
         "days": [{"d": d, "n": history.get(b["id"], {}).get(d, 0)} for d in days]}
        for b in BLOGS
    ]
    data["history"] = history
    data["updated"] = datetime.now(KST).strftime("%Y-%m-%d %H:%M")
    data.setdefault("youtube", {"viewsYesterday": 0, "viewsPrev": 0, "subs": 0})
    data.setdefault("coupang", {"revenueYesterday": 0, "clicksYesterday": 0,
                                "ordersYesterday": 0, "revenueMonth": 0})
    data["errors"] = errors

    with open(DATA, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)

    for b in data["blogs"]:
        print(b["id"], " ".join(f'{x["d"][5:]}:{x["n"]}' for x in b["days"]))
    if errors:
        print("오류:", *errors, sep="\n  ")


if __name__ == "__main__":
    main()
