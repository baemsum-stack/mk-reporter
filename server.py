"""
경제지 증권부 기자 대시보드 - Render 서버
역할: 로컬에서 collect.py로 생성된 cache/*.json 을 읽어 API 제공
데스크 현황: 한국기자협회 인사 페이지 스크래핑
"""
import os
import json
import re
import time
from datetime import datetime
from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS

try:
    import requests
    from bs4 import BeautifulSoup
    HAS_REQUESTS = True
except ImportError:
    HAS_REQUESTS = False

app = Flask(__name__, static_folder="static", static_url_path="")
CORS(app)

CACHE_DIR = "cache"

MEDIA_NAMES = {
    "mk":     "매일경제",
    "hk":     "한국경제",
    "seoul":  "서울경제",
    "fn":     "파이낸셜뉴스",
    "mt":     "머니투데이",
    "edaily": "이데일리",
    "etoday": "이투데이",
}


def load_cache(media_key):
    path = os.path.join(CACHE_DIR, f"{media_key}.json")
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def load_all_cache():
    result = {}
    for key in MEDIA_NAMES:
        data = load_cache(key)
        if data:
            result[key] = data
    return result


# ── 데스크 캐시 ─────────────────────────────────────────
_desk_cache = {}
_desk_fetched_at = 0
DESK_TTL = 3600  # 1시간

MEDIA_SEARCH_NAMES = {
    "mk":     ["매일경제", "매경"],
    "hk":     ["한국경제", "한경"],
    "seoul":  ["서울경제"],
    "fn":     ["파이낸셜뉴스", "파이낸셜"],
    "mt":     ["머니투데이"],
    "edaily": ["이데일리"],
    "etoday": ["이투데이"],
}

DESK_ROLES = ["편집국장", "증권부장", "증권부 부장", "경제부장", "금융부장"]

def fetch_desk_info():
    """한국기자협회 최근 인사 기사에서 경제지 데스크 정보 파싱"""
    if not HAS_REQUESTS:
        return {}

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    }

    result = {k: [] for k in MEDIA_NAMES}

    try:
        # 한국기자협회 인사 목록 페이지
        list_url = "https://www.journalist.or.kr/m/m_article_list_all.html?page=1&category=5"
        r = requests.get(list_url, headers=headers, timeout=10)
        if not r.ok:
            return {}

        soup = BeautifulSoup(r.text, "html.parser")
        # 최근 인사 기사 링크 수집 (최대 5개)
        links = []
        for a in soup.select("a[href*='m_article']"):
            href = a.get("href", "")
            title = a.get_text(strip=True)
            if "인사" in title and href not in links:
                links.append(href)
            if len(links) >= 5:
                break

        for link in links:
            url = "https://www.journalist.or.kr" + link if link.startswith("/") else link
            try:
                ar = requests.get(url, headers=headers, timeout=10)
                if not ar.ok:
                    continue
                asoup = BeautifulSoup(ar.text, "html.parser")
                content = asoup.get_text(" ", strip=True)

                # 각 매체별 데스크 파싱
                for media_key, search_names in MEDIA_SEARCH_NAMES.items():
                    for sname in search_names:
                        # "매일경제 ... 증권부장 홍길동" 패턴 탐색
                        for role in DESK_ROLES:
                            pattern = rf"{re.escape(sname)}[^.]*?{re.escape(role)}\s*([가-힣]{{2,4}})"
                            m = re.search(pattern, content)
                            if m:
                                name = m.group(1)
                                # 중복 체크
                                already = any(d["role"] == role and d["name"] == name for d in result[media_key])
                                if not already:
                                    result[media_key].append({
                                        "role": role,
                                        "name": name,
                                        "src": url,
                                        "ok": True,
                                    })
            except Exception:
                continue

        # 직함 순서 정렬 (편집국장 > 증권부장 순)
        role_order = {r: i for i, r in enumerate(DESK_ROLES)}
        for key in result:
            result[key].sort(key=lambda x: role_order.get(x["role"], 99))

        return result
    except Exception:
        return {}


def get_desk(media_key=None):
    global _desk_cache, _desk_fetched_at
    now = time.time()
    if not _desk_cache or now - _desk_fetched_at > DESK_TTL:
        fetched = fetch_desk_info()
        if fetched:
            _desk_cache = fetched
            _desk_fetched_at = now
    if media_key:
        return _desk_cache.get(media_key, [])
    return _desk_cache


# ── API ──────────────────────────────────────────────────

@app.route("/api/desk")
def api_desk():
    """매체별 데스크 현황 (편집국장, 증권부장 등)"""
    media_key = request.args.get("media", "")
    if media_key:
        if media_key not in MEDIA_NAMES:
            return jsonify({"error": "잘못된 매체 키"}), 400
        return jsonify({"media": media_key, "desk": get_desk(media_key)})
    else:
        return jsonify({"desk": get_desk()})


@app.route("/api/media")
def api_media():
    """사용 가능한 매체 목록 + 마지막 업데이트 시간"""
    media_info = []
    for key, name in MEDIA_NAMES.items():
        data = load_cache(key)
        media_info.append({
            "key": key,
            "name": name,
            "last_updated": data["last_updated"] if data else None,
            "reporter_count": len(data["reporters"]) if data else 0,
        })
    return jsonify({"media": media_info})


@app.route("/api/reporters")
def api_reporters():
    """전체 또는 특정 매체 기자 목록
    query params:
      media=mk (특정 매체, 없으면 전체 합산)
      limit=50 (기자 수 제한, 기본 50)
    """
    media_key = request.args.get("media", "")
    limit = int(request.args.get("limit", 50))

    if media_key:
        if media_key not in MEDIA_NAMES:
            return jsonify({"error": "잘못된 매체 키"}), 400
        data = load_cache(media_key)
        if not data:
            return jsonify({"error": "데이터 없음. 로컬에서 collect.py 실행 후 push 필요"}), 404
        return jsonify({
            "media": media_key,
            "media_name": MEDIA_NAMES[media_key],
            "reporters": data["reporters"][:limit],
            "total": len(data["reporters"]),
            "last_updated": data.get("last_updated"),
        })
    else:
        # 전체 매체 합산
        all_data = load_all_cache()
        combined = {}
        last_updated = {}
        for key, data in all_data.items():
            last_updated[key] = data.get("last_updated")
            for rep in data.get("reporters", []):
                name = rep["name"]
                if name not in combined:
                    combined[name] = {
                        "name": name,
                        "media": key,
                        "media_name": MEDIA_NAMES[key],
                        "article_count": rep["article_count"],
                        "recent_articles": rep.get("recent_articles", []),
                        "top_categories": rep.get("top_categories", {}),
                        "recent_date": rep.get("recent_date", ""),
                    }
                else:
                    combined[name]["article_count"] += rep["article_count"]
                    combined[name]["recent_articles"] += rep.get("recent_articles", [])

        sorted_reporters = sorted(combined.values(), key=lambda x: -x["article_count"])[:limit]
        return jsonify({
            "reporters": sorted_reporters,
            "total": len(combined),
            "last_updated": last_updated,
        })


@app.route("/api/reporters/<media_key>")
def api_reporters_by_media(media_key):
    """특정 매체 기자 목록"""
    limit = int(request.args.get("limit", 50))
    if media_key not in MEDIA_NAMES:
        return jsonify({"error": "잘못된 매체 키"}), 400
    data = load_cache(media_key)
    if not data:
        return jsonify({"error": "데이터 없음"}), 404
    return jsonify({
        "media": media_key,
        "media_name": MEDIA_NAMES[media_key],
        "reporters": data["reporters"][:limit],
        "total": len(data["reporters"]),
        "last_updated": data.get("last_updated"),
        "date": data.get("date"),
    })


@app.route("/api/articles/<media_key>")
def api_articles(media_key):
    """특정 매체 최근 기사 목록"""
    limit = int(request.args.get("limit", 100))
    if media_key not in MEDIA_NAMES:
        return jsonify({"error": "잘못된 매체 키"}), 400
    data = load_cache(media_key)
    if not data:
        return jsonify({"error": "데이터 없음"}), 404
    return jsonify({
        "media": media_key,
        "articles": data.get("articles", [])[-limit:],
        "last_updated": data.get("last_updated"),
    })


@app.route("/api/summary")
def api_summary():
    """전체 매체 요약 (대시보드 메인용)"""
    all_data = load_all_cache()
    summary = []
    for key, name in MEDIA_NAMES.items():
        data = all_data.get(key)
        if data:
            top = data["reporters"][:5]
            summary.append({
                "key": key,
                "name": name,
                "reporter_count": len(data["reporters"]),
                "top_reporters": [{"name": r["name"], "count": r["article_count"]} for r in top],
                "last_updated": data.get("last_updated"),
                "date": data.get("date"),
            })
        else:
            summary.append({
                "key": key,
                "name": name,
                "reporter_count": 0,
                "top_reporters": [],
                "last_updated": None,
                "date": None,
            })
    return jsonify({"summary": summary, "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")})


# ── 프론트엔드 ───────────────────────────────────────────

@app.route("/")
def index():
    static_index = os.path.join(app.static_folder or "static", "index.html")
    if os.path.exists(static_index):
        return send_from_directory(app.static_folder, "index.html")
    all_data = load_all_cache()
    lines = ["<h2>증권부 기자 대시보드 API</h2><ul>"]
    for key, name in MEDIA_NAMES.items():
        data = all_data.get(key)
        status = f"{len(data['reporters'])}명 · {data.get('last_updated','')}" if data else "데이터 없음"
        lines.append(f"<li><b>{name}</b>: {status}</li>")
    lines.append("</ul>")
    lines.append("<p>엔드포인트: /api/summary · /api/reporters?media=mk · /api/reporters/hk · /api/articles/mk</p>")
    return "\n".join(lines)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5050))
    print(f"서버 시작: http://localhost:{port}")
    app.run(host="0.0.0.0", port=port, debug=False)
