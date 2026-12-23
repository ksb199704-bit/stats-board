"""네이버 블로그 공개 방문자수를 모아 data.json 을 만드는 스크립트

- 로그인 없이 공개 방문자 카운터만 읽습니다
- 네이버는 최근 5일치만 주므로 매일 실행해서 history 에 쌓아 둡니다
- 오늘(진행 중인 날) 숫자도 포함해서 30분마다 갱신합니다
"""
import json
import os
import re
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

BLOGS = [
    {"id": "gavis_", "name": "GAVIS"},
    {"id": "ballog365", "name": "하루한팁"},
    {"id": "sportrend", "name": "생활한끗"},
]
YT_CHANNELS = [
    {"handle": "@갸꿀", "name": "갸꿀"},
    {"handle": "@생활한끗tip", "name": "생활한끗tip"},
    {"handle": "@popcomparetv", "id": "UCPep6SVqHzXeK-XnFIxR4aA", "name": "PopCompare"},
]
YT_URL = "https://www.googleapis.com/youtube/v3/channels?part=statistics&{}={}&key={}"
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


def fetch_yt(handle, key, cid=None):
    url = YT_URL.format("id", cid, key) if cid else YT_URL.format("forHandle", urllib.parse.quote(handle), key)
    with urllib.request.urlopen(url, timeout=20) as r:
        js = json.load(r)
    items = js.get("items") or []
    if not items:
        raise RuntimeError(f"{handle}: 유튜브 채널을 찾지 못했어요")
    st = items[0]["statistics"]
    return int(st.get("viewCount", 0)), int(st.get("subscriberCount", 0)), int(st.get("videoCount", 0))


def collect_youtube(data, today, errors):
    key = os.environ.get("YT_API_KEY", "").strip()
    yth = data.get("yt_history", {})
    if not key:
        errors.append("YT_API_KEY 가 없어서 유튜브는 건너뛰었어요")
    for c in YT_CHANNELS:
        h = yth.setdefault(c["handle"], {})
        if key:
            try:
                views, subs, vids = fetch_yt(c["handle"], key, c.get("id"))
                first = h.get(today.isoformat(), {}).get("v0", views)
                h[today.isoformat()] = {"v0": first, "v": views, "s": subs, "n": vids}  # 그날 첫 값과 마지막 누적값
            except Exception as e:
                errors.append(str(e))
        cutoff = (today - timedelta(days=KEEP_DAYS)).isoformat()
        yth[c["handle"]] = {d: x for d, x in sorted(h.items()) if d >= cutoff}
    data["yt_history"] = yth

    def daily(h, d):  # 그날 조회수 = 그날 누적 - 전날 누적
        cur = h.get(d.isoformat()); prev = h.get((d - timedelta(days=1)).isoformat())
        if not cur:
            return 0
        base = prev["v"] if prev else cur.get("v0", cur["v"])  # 전날 기록이 없으면 그날 첫 수집 이후만
        return max(cur["v"] - base, 0)

    out = []
    for c in YT_CHANNELS:
        h = yth.get(c["handle"], {})
        last = h[max(h)] if h else {"v": 0, "s": 0, "n": 0}
        y = h.get((today - timedelta(days=1)).isoformat())
        out.append({
            "id": c["handle"], "name": c["name"],
            "days": [{"d": (today - timedelta(days=i)).isoformat(),
                      "n": daily(h, today - timedelta(days=i))} for i in range(6, -1, -1)],
            "subs": last["s"], "subsDelta": last["s"] - y["s"] if y else 0,
            "videos": last["n"], "totalViews": last["v"],
        })
    data["youtube"] = out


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
    collect_youtube(data, today, errors)
    data.pop("coupang", None)
    data["errors"] = errors

    with open(DATA, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)

    for b in data["blogs"]:
        print(b["id"], " ".join(f'{x["d"][5:]}:{x["n"]}' for x in b["days"]))
    if errors:
        print("오류:", *errors, sep="\n  ")


if __name__ == "__main__":
    main()
