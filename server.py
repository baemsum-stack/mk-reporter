"""
Render용 서버 - 캐시 파일만 읽어서 제공 (수집 안 함)
"""
import os, json
from datetime import date
from flask import Flask, jsonify, send_from_directory
from flask_cors import CORS

DESK_INFO = {
    "mk": [
        {"role": "편집국장", "name": "김대영", "sub": "1995년 입사, 금융·산업·컨슈머부장 역임", "src": "2024.10 한국기자협회", "ok": True},
        {"role": "증권부장직대", "name": "강두순", "sub": "증권부장 직무대행", "src": "2026.01.19 매일경제 인사", "ok": True},
    ],
    "hk": [
        {"role": "편집국장", "name": "김용준", "sub": "2026.02 선임", "src": "2026.02 한경 공식발표", "ok": True},
        {"role": "증권부장", "name": "김동윤", "sub": "편집국 증권부장", "src": "2026.03 한경미디어그룹 인사", "ok": True},
    ],
    "seoul": [
        {"role": "편집국장", "name": "이철균", "sub": "2001년 입사, 부동산·증권·경제부 역임", "src": "2025.02.04 한국기자협회 인사", "ok": True},
        {"role": "마켓시그널부장", "name": "황정원", "sub": "마켓시그널부장", "src": "2025.02.04 한국기자협회 인사", "ok": True},
    ],
    "fn": [
        {"role": "편집국장", "name": "김홍재", "sub": "편집국장", "src": "파이낸셜뉴스 홈페이지", "ok": True},
        {"role": "증권부장", "name": "오승범", "sub": "증권부장", "src": "2024.08 파이낸셜뉴스 인사", "ok": True},
    ],
    "mt": [
        {"role": "편집국장", "name": "박재범", "sub": "2026.01 선임", "src": "2026.01 인사 종합", "ok": True},
        {"role": "증권부장", "name": "김명룡", "sub": "증권부장", "src": "2026.01 인사 종합", "ok": True},
    ],
    "edaily": [
        {"role": "편집보도국장", "name": "류성", "sub": "상무, 바이오플랫폼센터장 겸직", "src": "2025.11.28 인사 확인", "ok": True},
        {"role": "증권시장부장", "name": "양희동", "sub": "증권시장부장", "src": "2026.07.30 뉴스와이어 인사", "ok": True},
    ],
    "etoday": [
        {"role": "편집국장", "name": "이초희", "sub": "이사대우 승진", "src": "2026.01 언론인 인사 종합", "ok": True},
        {"role": "마켓부장", "name": "구성헌", "sub": "마켓부 담당", "src": "2026.01 언론인 인사 종합", "ok": True},
    ],
}

MEDIA_LIST = ["mk", "hk", "seoul", "fn", "mt", "edaily", "etoday"]
CACHE_DIR = "cache"

app = Flask(__name__, static_folder="static")
CORS(app)


def load_cache(media_key):
    path = os.path.join(CACHE_DIR, f"{media_key}.json")
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


@app.route("/")
def index():
    return send_from_directory("static", "index.html")


@app.route("/api/desk")
def get_desk():
    return jsonify(DESK_INFO)


@app.route("/api/reporters")
def get_reporters():
    media_key = __import__('flask').request.args.get("media", "mk")
    if media_key not in MEDIA_LIST:
        return jsonify({"error": "잘못된 매체"}), 400
    cached = load_cache(media_key)
    if cached:
        return jsonify({"reporters": cached.get("reporters", []), "last_updated": cached.get("last_updated")})
    return jsonify({"reporters": [], "last_updated": None})


@app.route("/api/articles")
def get_articles():
    media_key = __import__('flask').request.args.get("media", "mk")
    if media_key not in MEDIA_LIST:
        return jsonify({"error": "잘못된 매체"}), 400
    cached = load_cache(media_key)
    if cached:
        return jsonify({"articles": cached.get("articles", [])})
    return jsonify({"articles": []})


@app.route("/api/progress")
def get_progress():
    media_key = __import__('flask').request.args.get("media", "mk")
    cached = load_cache(media_key)
    if cached:
        return jsonify({
            "status": "done",
            "current": len(cached.get("articles", [])),
            "total": len(cached.get("articles", [])),
            "message": f"완료! {len(cached.get('reporters', []))}명 기자",
            "last_updated": cached.get("last_updated"),
            "has_cache": True,
            "cache_date": cached.get("date"),
        })
    return jsonify({"status": "idle", "current": 0, "total": 0, "message": "데이터 없음. 로컬에서 수집 후 push 해주세요.", "has_cache": False})


@app.route("/api/status")
def get_status():
    result = {}
    for key in MEDIA_LIST:
        cached = load_cache(key)
        result[key] = {
            "has_data": cached is not None,
            "last_updated": cached.get("last_updated") if cached else None,
            "reporter_count": len(cached.get("reporters", [])) if cached else 0,
        }
    return jsonify(result)


if __name__ == "__main__":
    os.makedirs(CACHE_DIR, exist_ok=True)
    port = int(os.environ.get("PORT", 5050))
    print(f"서버 시작: http://0.0.0.0:{port}")
    app.run(host="0.0.0.0", port=port, debug=False)
