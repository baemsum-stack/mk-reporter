import requests
from bs4 import BeautifulSoup
import time, random, re, threading, os, json
from collections import defaultdict
from datetime import datetime, date
from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept-Language": "ko-KR,ko;q=0.9",
    "Referer": "https://news.naver.com/",
}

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

MEDIA_LIST = {
    "mk":     {"name": "매일경제", "oid": "009"},
    "hk":     {"name": "한국경제", "oid": "015"},
    "seoul":  {"name": "서울경제", "oid": "011"},
    "fn":     {"name": "파이낸셜뉴스", "oid": "014"},
    "mt":     {"name": "머니투데이", "oid": "008"},
    "edaily": {"name": "이데일리", "oid": "018"},
    "etoday": {"name": "이투데이", "oid": "etoday"},  # 자체 사이트 수집
}

CACHE_DIR = "cache"
os.makedirs(CACHE_DIR, exist_ok=True)

media_state = {
    k: {"status": "idle", "current": 0, "total": 0, "message": "", "last_updated": None}
    for k in MEDIA_LIST
}
locks = {k: threading.Lock() for k in MEDIA_LIST}


def cache_path(media_key):
    return os.path.join(CACHE_DIR, f"{media_key}.json")


def load_cache(media_key):
    path = cache_path(media_key)
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if data.get("date") == str(date.today()):
            return data
    except Exception:
        pass
    return None


def save_cache(media_key, data):
    path = cache_path(media_key)
    data["date"] = str(date.today())
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def safe_get(url, retries=3, extra_headers=None):
    headers = dict(HEADERS)
    if extra_headers:
        headers.update(extra_headers)
    for i in range(retries):
        try:
            r = requests.get(url, headers=headers, timeout=12)
            r.raise_for_status()
            return r
        except Exception:
            time.sleep(2 * (i + 1))
    return None


def parse_name(text):
    if not text:
        return []
    text = re.sub(r'[\w.-]+@[\w.-]+', '', text)
    names = re.findall(r'([가-힣]{2,4})\s*기자', text)
    names += re.findall(r'([가-힣]{2,4})\s*(?:특파원|선임기자|수석기자|에디터)', text)
    names += re.findall(r'기자\s*([가-힣]{2,4})', text)
    blacklist = {
        '경제','증권','금융','기업','산업','국제','정치','사회','문화','매일','종합','편집',
        '디지털','글로벌','코스피','코스닥','주식','투자','시장','뉴스','온라인','모바일',
        '인턴','수습','연습생','이투데이','마켓','시황','공시','특징','채권','환율'
    }
    result = []
    for n in names:
        if n not in blacklist and len(n) >= 2:
            if not any(kw in n for kw in ['인턴', '수습', '연습']):
                result.append(n)
    return list(set(result))


# ── 네이버 뉴스 수집 (매일경제, 한국경제 등)
def fetch_list_naver(oid, page=1):
    url = f"https://news.naver.com/main/list.naver?mode=LS2D&mid=shm&sid1=101&sid2=258&oid={oid}&page={page}"
    r = safe_get(url)
    if not r:
        return []
    soup = BeautifulSoup(r.text, "html.parser")
    articles = []
    for item in soup.select("ul.type06_headline li, ul.type06 li"):
        a = item.select_one("dt:not(.photo) a") or item.select_one("dt a")
        if a and a.get("href"):
            articles.append({"title": a.get_text(strip=True), "url": a["href"]})
    return articles


def fetch_detail_naver(url):
    r = safe_get(url)
    if not r:
        print(f"[WARN] fetch failed: {url}")
        return {"reporters": [], "date": "", "category": ""}
    soup = BeautifulSoup(r.text, "html.parser")
    byline = ""
    sels = [
        "div.media_end_head_journalist em.media_end_head_journalist_name",
        "em.media_end_head_journalist_name",
        "div.byline", "span.byline_s", "p.byline",
        "span.journalist_name", "span.author", "p.author"
    ]
    for sel in sels:
        els = soup.select(sel)
        if els:
            byline = " ".join(el.get_text() for el in els)
            break
    if not byline:
        meta = soup.find("meta", {"name": "author"}) or soup.find("meta", {"property": "og:author"})
        if meta:
            byline = meta.get("content", "")
    if not byline:
        body = soup.select_one("div#articleBodyContents") or soup.select_one("div.article_body")
        if body:
            byline = body.get_text()[-200:]
    print(f"[DEBUG] url={url[-30:]} byline={byline[:30] if byline else 'EMPTY'} reporters={parse_name(byline)}")
    date_el = (
        soup.select_one("span.media_end_head_info_datestamp_time._ARTICLE_DATE_TIME")
        or soup.select_one("span.media_end_head_info_datestamp_time")
        or soup.select_one("span.t11")
    )
    cat_el = soup.select_one("em.media_end_categorize_item")
    return {
        "reporters": parse_name(byline),
        "date": date_el.get_text(strip=True) if date_el else "",
        "category": cat_el.get_text(strip=True) if cat_el else "증권",
    }


# ── 이투데이 자체 사이트 수집
def fetch_list_etoday(page=1):
    url = f"https://www.etoday.co.kr/market?page={page}"
    r = safe_get(url, extra_headers={"Referer": "https://www.etoday.co.kr/"})
    if not r:
        return []
    soup = BeautifulSoup(r.text, "html.parser")
    articles = []
    for a in soup.find_all("a"):
        href = a.get("href", "")
        if "/news/view/" not in href:
            continue
        title = a.get_text(strip=True)
        if title and len(title) > 5:
            full_url = "https://www.etoday.co.kr" + href if href.startswith("/") else href
            # trc 파라미터 제거
            full_url = full_url.split("?")[0]
            articles.append({"title": title, "url": full_url})
    # 중복 제거
    seen, result = set(), []
    for art in articles:
        if art["url"] not in seen:
            seen.add(art["url"])
            result.append(art)
    return result


def fetch_detail_etoday(url):
    r = safe_get(url, extra_headers={"Referer": "https://www.etoday.co.kr/market"})
    if not r:
        return {"reporters": [], "date": "", "category": "마켓"}
    soup = BeautifulSoup(r.text, "html.parser")

    reporters = []

    # property="dd:author" 로 기자 이름 추출 (이투데이 전용)
    dd_author = soup.find("meta", {"property": "dd:author"})
    if dd_author:
        name = dd_author.get("content", "").strip()
        if name and 2 <= len(name) <= 4:
            reporters = [name]

    # 못 찾으면 텍스트에서 추출
    if not reporters:
        full_text = soup.get_text()
        blacklist = {"이투데이","마켓","시황","특징","공시","채권","환율","증권","경제","금융","입력","수정"}
        matches = re.findall(r'([가-힣]{2,4})\s*기자', full_text[:3000])
        reporters = list(set([m for m in matches if m not in blacklist]))

    date_el = soup.find("meta", {"property": "article:published_time"})
    date_str = date_el.get("content", "")[:10] if date_el else ""

    return {
        "reporters": reporters,
        "date": date_str,
        "category": "마켓",
    }


def run_scrape(media_key, pages=5):
    state = media_state[media_key]
    is_etoday = (media_key == "etoday")
    oid = MEDIA_LIST[media_key]["oid"]

    with locks[media_key]:
        state.update({"status": "running", "current": 0, "total": 0, "message": "기사 목록 수집 중..."})

    all_articles = []
    for page in range(1, pages + 1):
        with locks[media_key]:
            state["message"] = f"페이지 {page}/{pages} 수집 중..."
        if is_etoday:
            all_articles.extend(fetch_list_etoday(page))
        else:
            all_articles.extend(fetch_list_naver(oid, page))
        time.sleep(random.uniform(1.0, 2.0))

    seen, unique = set(), []
    for a in all_articles:
        if a["url"] not in seen:
            seen.add(a["url"])
            unique.append(a)

    with locks[media_key]:
        state["total"] = len(unique)

    stats = defaultdict(lambda: {"count": 0, "articles": [], "categories": defaultdict(int), "recent_date": ""})
    enriched = []

    for i, art in enumerate(unique):
        with locks[media_key]:
            state["current"] = i + 1
            state["message"] = f"기사 {i+1}/{len(unique)}: {art['title'][:25]}..."

        if is_etoday:
            detail = fetch_detail_etoday(art["url"])
        else:
            detail = fetch_detail_naver(art["url"])

        enriched.append({**art, **detail})
        for rep in detail["reporters"]:
            stats[rep]["count"] += 1
            stats[rep]["articles"].append({"title": art["title"], "url": art["url"], "date": detail["date"]})
            if detail["category"]:
                stats[rep]["categories"][detail["category"]] += 1
        time.sleep(random.uniform(1.0, 2.0))

    result = sorted([{
        "name": n,
        "article_count": s["count"],
        "recent_articles": s["articles"][-5:],
        "top_categories": dict(sorted(s["categories"].items(), key=lambda x: -x[1])[:3]),
        "recent_date": s["recent_date"],
    } for n, s in stats.items()], key=lambda x: -x["article_count"])

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    save_cache(media_key, {"reporters": result, "articles": enriched[-50:], "last_updated": now})

    with locks[media_key]:
        state.update({"status": "done", "message": f"완료! {len(result)}명 기자 추정", "last_updated": now})


app = Flask(__name__, static_folder="static")
CORS(app)


@app.route("/")
def index():
    return send_from_directory("static", "index.html")


@app.route("/api/test_scrape")
def test_scrape():
    try:
        oid = "009"
        url = f"https://news.naver.com/main/list.naver?mode=LS2D&mid=shm&sid1=101&sid2=258&oid={oid}&page=1"
        r = safe_get(url)
        if not r:
            return jsonify({"error": "fetch failed"})
        soup = BeautifulSoup(r.text, "html.parser")
        articles = []
        for item in soup.select("ul.type06_headline li, ul.type06 li"):
            a = item.select_one("dt:not(.photo) a") or item.select_one("dt a")
            if a and a.get("href"):
                articles.append({"title": a.get_text(strip=True), "url": a["href"]})
        if not articles:
            return jsonify({"error": "no articles", "html_sample": r.text[:500]})
        first = articles[0]
        # URL 변환 (모바일 → PC)
        pc_url = first["url"].replace("n.news.naver.com/mnews/article/", "news.naver.com/article/")
        pc_url = pc_url.split("?")[0]
        r2 = safe_get(pc_url)
        html_sample = ""
        byline_found = ""
        meta_val = ""
        if r2:
            s2 = BeautifulSoup(r2.text, "html.parser")
            sels = ["em.media_end_head_journalist_name", "span.byline_s", "div.byline", "span.journalist_name"]
            for sel in sels:
                els = s2.select(sel)
                if els:
                    byline_found = sel + ": " + els[0].get_text()
                    break
            meta = s2.find("meta", {"name": "author"})
            meta_val = meta.get("content", "") if meta else ""
            html_sample = r2.text[1500:2500]
        detail = fetch_detail_naver(first["url"])
        return jsonify({
            "article_count": len(articles),
            "original_url": first["url"],
            "pc_url": pc_url,
            "status_code": r2.status_code if r2 else None,
            "byline_found": byline_found,
            "meta_author": meta_val,
            "html_sample": html_sample,
            "detail": detail,
        })
    except Exception as e:
        import traceback
        return jsonify({"error": str(e), "traceback": traceback.format_exc()})


@app.route("/api/desk")
def get_desk():
    return jsonify(DESK_INFO)


@app.route("/api/start", methods=["POST"])
def start():
    data = request.get_json(silent=True) or {}
    pages = min(int(data.get("pages", 5)), 20)
    media_key = data.get("media", "mk")
    force = data.get("force", False)
    if media_key not in MEDIA_LIST:
        return jsonify({"error": "잘못된 매체"}), 400
    state = media_state[media_key]
    if state["status"] == "running":
        return jsonify({"ok": True, "message": "이미 수집 중"})
    if not force and load_cache(media_key):
        with locks[media_key]:
            state["status"] = "done"
            state["message"] = "오늘 수집 완료 (캐시)"
        return jsonify({"ok": True, "cached": True})
    def run_with_log(mk, pg):
        try:
            run_scrape(mk, pg)
        except Exception as e:
            import traceback
            print(f"[ERROR] {mk}: {e}")
            traceback.print_exc()
    threading.Thread(target=run_with_log, args=(media_key, pages), daemon=True).start()
    return jsonify({"ok": True, "cached": False})


@app.route("/api/progress")
def get_progress():
    media_key = request.args.get("media", "mk")
    if media_key not in media_state:
        return jsonify({"error": "잘못된 매체"}), 400
    state = media_state[media_key]
    cached = load_cache(media_key)
    with locks[media_key]:
        return jsonify({
            "status": state["status"], "current": state["current"],
            "total": state["total"], "message": state["message"],
            "last_updated": state["last_updated"],
            "has_cache": cached is not None,
            "cache_date": cached.get("date") if cached else None,
        })


@app.route("/api/reporters")
def get_reporters():
    media_key = request.args.get("media", "mk")
    if media_key not in MEDIA_LIST:
        return jsonify({"error": "잘못된 매체"}), 400
    cached = load_cache(media_key)
    if cached:
        return jsonify({"reporters": cached.get("reporters", []), "last_updated": cached.get("last_updated")})
    state = media_state[media_key]
    with locks[media_key]:
        return jsonify({"reporters": [], "last_updated": state["last_updated"]})


@app.route("/api/articles")
def get_articles():
    media_key = request.args.get("media", "mk")
    if media_key not in MEDIA_LIST:
        return jsonify({"error": "잘못된 매체"}), 400
    cached = load_cache(media_key)
    if cached:
        return jsonify({"articles": cached.get("articles", [])})
    return jsonify({"articles": []})


@app.route("/api/reset", methods=["POST"])
def reset():
    data = request.get_json(silent=True) or {}
    media_key = data.get("media", "mk")
    if media_key not in MEDIA_LIST:
        return jsonify({"error": "잘못된 매체"}), 400
    path = cache_path(media_key)
    if os.path.exists(path):
        os.remove(path)
    with locks[media_key]:
        media_state[media_key].update({"status": "idle", "current": 0, "total": 0, "message": ""})
    return jsonify({"ok": True})


if __name__ == "__main__":
    os.makedirs("static", exist_ok=True)
    print("서버 시작: http://localhost:5050")
    print(f"오늘 날짜: {date.today()} — 매체별 하루 1회 자동 수집")
    app.run(host="0.0.0.0", port=5050, debug=False)
