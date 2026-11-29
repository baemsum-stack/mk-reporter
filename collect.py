"""
경제지 증권부 기자 수집기 - 언론사별 맞춤 수집
사용법:
  python collect.py --media mk --pages 5
  python collect.py --all --pages 5
"""
import requests
from bs4 import BeautifulSoup
import time, random, re, os, json, argparse
from collections import defaultdict
from datetime import datetime, date

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept-Language": "ko-KR,ko;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

CACHE_DIR = "cache"
os.makedirs(CACHE_DIR, exist_ok=True)

# author 소속 캐시 (중복 요청 방지)
author_org_cache = {}


def safe_get(url, retries=3, referer=None):
    headers = dict(HEADERS)
    if referer:
        headers["Referer"] = referer
    for i in range(retries):
        try:
            r = requests.get(url, headers=headers, timeout=12)
            r.raise_for_status()
            return r
        except Exception as e:
            print(f"    [재시도 {i+1}] {e}")
            # 429 Too Many Requests: 더 길게 대기
            if "429" in str(e):
                wait = 10 * (i + 1)
                print(f"    [429] {wait}초 대기...")
                time.sleep(wait)
            else:
                time.sleep(2 * (i + 1))
    return None


# 기자가 아닌 직함 키워드
NON_REPORTER_TITLES = [
    '대표', '이사', '팀장', '부장', '센터장', '본부장', '위원장', '원장', '소장',
    '교수', '박사', '연구원', '연구위원', '애널리스트', '펀드매니저', '포트폴리오',
    '운용', '자산', '투자', '증권사', '은행', '보험', '컨설팅', '회계', '법인',
    '협회', '연구소', '기관', '공사', '공단', '재단', '학회',
]

def parse_name(text):
    if not text:
        return []
    text = re.sub(r'[\w.-]+@[\w.-]+', '', text)
    # 직함이 붙은 경우 제외 (예: "목대균 KCGI자산운용 대표")
    for title in NON_REPORTER_TITLES:
        if title in text:
            return []
    # "기자" 제거 후 이름만 추출
    text = text.replace("기자", "")
    names = re.findall(r'([가-힣]{2,4})', text.strip())
    blacklist = {
        '경제','증권','금융','기업','산업','국제','정치','사회','문화','매일','종합','편집',
        '디지털','글로벌','코스피','코스닥','주식','투자','시장','뉴스','온라인','모바일',
        '인턴','수습','연습생','이투데이','마켓','시황','공시','특징','채권','환율','입력','수정',
        '머니','투데이','파이낸셜','서울','한국','이데일리','매일경제','한국경제'
    }
    return list(set([n for n in names if n not in blacklist and len(n) >= 2
                     and not any(kw in n for kw in ['인턴', '수습'])]))


# ════════════════════════════════════════
# 매일경제 (mk.co.kr)
# ════════════════════════════════════════
def fetch_mk(pages=10, days=5):
    """매일경제 - 네이버 날짜별 수집 (최근 5일)"""
    from datetime import timedelta
    cutoff = date.today() - timedelta(days=days)
    print(f"\n[매일경제] 네이버 날짜별 수집 (최근 {days}일, {cutoff} 이후)")
    articles = []
    # 네이버 날짜별 수집 (최근 days일)
    from datetime import timedelta
    for d in range(days):
        target_date = date.today() - timedelta(days=d)
        date_str_url = target_date.strftime("%Y%m%d")
        print(f"  날짜: {target_date}")
        for page in range(1, 20):
            url = f"https://news.naver.com/main/list.naver?mode=LS2D&mid=shm&sid1=101&sid2=258&oid=009&date={date_str_url}&page={page}"
            r = safe_get(url, referer="https://news.naver.com/")
            if not r:
                break
            soup = BeautifulSoup(r.text, "html.parser")
            links = list(set([
                a.get("href", "") for a in soup.find_all("a")
                if "mnews/article/009" in a.get("href", "")
            ]))
            if not links:
                break
            print(f"    페이지 {page}: {len(links)}개")
            for link in links:
                articles.append({"url": link.split("?")[0], "title": "", "source": "naver"})
            time.sleep(random.uniform(0.5, 1.0))

    # 중복 제거
    seen, unique = set(), []
    for a in articles:
        if a["url"] not in seen:
            seen.add(a["url"])
            unique.append(a)

    print(f"  총 {len(unique)}개 기사 상세 수집")
    results = []
    for i, art in enumerate(unique):
        r = safe_get(art["url"], referer="https://www.mk.co.kr/news/stock/")
        if not r:
            continue
        soup = BeautifulSoup(r.text, "html.parser")

        # 기자 이름
        name_meta = soup.find("meta", {"name": "author"})
        name = name_meta.get("content", "").strip() if name_meta else ""

        # 네이버 기사 → 원문(mk.co.kr) 이동해서 author ID 확인
        origin_soup = soup
        origin = soup.find("a", class_="media_end_head_origin_link")
        origin_url = origin.get("href", "") if origin else ""
        if not origin_url:
            mk_links = [a.get("href","") for a in soup.find_all("a") if "mk.co.kr" in a.get("href","") and ("/news/" in a.get("href","") or "/article/" in a.get("href",""))]
            origin_url = mk_links[0] if mk_links else ""
        if origin_url:
            r2 = safe_get(origin_url, referer="https://www.mk.co.kr/")
            if r2:
                origin_soup = BeautifulSoup(r2.text, "html.parser")
                name_meta2 = origin_soup.find("meta", {"name": "author"})
                if name_meta2:
                    name = name_meta2.get("content", "").strip()
            time.sleep(random.uniform(0.5, 1.0))

        # 직함 필터 (기고문 제외)
        if any(t in name for t in NON_REPORTER_TITLES):
            print(f"  [{i+1}/{len(unique)}] SKIP 기고문 - {name}")
            time.sleep(0.1)
            continue

        # 제목
        title_meta = origin_soup.find("meta", {"property": "og:title"})
        title = title_meta.get("content", "") if title_meta else art["url"]

        # author ID → 소속 확인
        author_meta = origin_soup.find("meta", {"property": "article:author"})
        author_url_meta = author_meta.get("content", "") if author_meta else ""
        author_id = re.search(r"/author/(\d+)", author_url_meta)

        org = "본지"
        if author_id:
            aid = author_id.group(1)
            if aid in author_org_cache:
                org = author_org_cache[aid]
            else:
                pr = safe_get(f"https://www.mk.co.kr/author/{aid}", referer="https://www.mk.co.kr/")
                if pr:
                    from bs4 import BeautifulSoup as BS2
                    sp2 = BS2(pr.text, "html.parser")
                    belong = sp2.select_one("span.belong")
                    belong_text = belong.get_text().strip() if belong else ""
                    if "매경에이엑스" in belong_text or "매경AX" in belong_text:
                        org = "AX"
                    else:
                        org = "본지"
                author_org_cache[aid] = org
            time.sleep(random.uniform(0.5, 1.0))

        date_meta = soup.find("meta", {"property": "article:published_time"})
        date_str = date_meta.get("content", "")[:10] if date_meta else ""

        # 날짜 범위 체크 (cutoff 이전 기사면 중단)
        if date_str and date_str < str(cutoff):
            print(f"  [{i+1}/{len(unique)}] 날짜 초과 ({date_str}) - 수집 중단")
            break

        print(f"  [{i+1}/{len(unique)}] {name} ({org}) - {title[:25]}")

        if name and org == "본지":
            results.append({"title": title, "url": art["url"], "reporters": [name],
                            "date": date_str, "category": "증권", "source": "site"})
        time.sleep(random.uniform(1.0, 2.0))
    return results


# ════════════════════════════════════════
# 한국경제 (자체 섹션 직접 수집)
# ════════════════════════════════════════
def fetch_hk_naver(pages=5):
    """한경 - 기자 프로필 페이지 기반 직접 수집

    koreamarket 섹션이 403 차단됨 → 증권부 기자 프로필 페이지에서 직접 수집
    """
    from datetime import timedelta
    cutoff_hk = str(date.today() - timedelta(days=5))

    # 한국경제 증권부(본지) 기자 ID 목록
    # hankyung.com/reporter/{ID}
    HK_REPORTERS = {
        "841": "이선아",
        "1608": "오현아",
        "6420": "심우일",
        "2280": "빈난새",
        "148": "양병훈",
        "802": "전범진",
        "1540": "박의명",
        "756": "배태웅",
        "3922": "이슬기",
        "575": "나수지",
        "435": "황정수",
        "2947": "김인엽",
        "692": "박재원",
        "236": "정소람",
    }

    print(f"\n[한국경제] 기자 프로필 기반 수집 (최근 30일, {cutoff_hk} 이후)")
    articles = []
    for rid, rname in HK_REPORTERS.items():
        profile_url = f"https://www.hankyung.com/reporter/{rid}"
        print(f"  기자 프로필 수집: {rname} ({rid})")
        for page in range(1, pages + 1):
            url = f"{profile_url}?page={page}" if page > 1 else profile_url
            r = safe_get(url, referer="https://www.hankyung.com/")
            if not r:
                break
            soup = BeautifulSoup(r.text, "html.parser")
            found = 0
            stop_reporter = False
            for a in soup.find_all("a", href=re.compile(r"hankyung\.com/article/\d+")):
                href = a.get("href", "")
                title = a.get_text(strip=True)
                if not href or not title or len(title) < 5:
                    continue
                date_m = re.search(r"/article/(\d{8})", href)
                if date_m:
                    art_date = date_m.group(1)
                    art_date_fmt = f"{art_date[:4]}-{art_date[4:6]}-{art_date[6:8]}"
                    if art_date_fmt < cutoff_hk:
                        stop_reporter = True
                        break
                articles.append({"url": href, "title": title, "reporter": rname, "category": "증권"})
                found += 1
            print(f"    페이지 {page}: {found}개 (누적 {len(articles)}개)")
            if stop_reporter or found == 0:
                break
            time.sleep(random.uniform(1.0, 1.5))

    # 중복 제거
    seen, unique = set(), []
    for a in articles:
        if a["url"] not in seen:
            seen.add(a["url"])
            unique.append(a)

    # 기사 개별 접근 없이 프로필 페이지에서 수집한 정보만 사용
    # (URL에서 날짜 추출, 기자 이름은 프로필에서 가져온 것 사용)
    results = []
    for art in unique:
        # URL에서 날짜 추출: /article/YYYYMMDD...
        date_str = ""
        date_m = re.search(r"/article/(\d{8})", art["url"])
        if date_m:
            d = date_m.group(1)
            date_str = f"{d[:4]}-{d[4:6]}-{d[6:8]}"

        if date_str and date_str < cutoff_hk:
            continue

        reporter_name = art["reporter"]
        clean_name = parse_name(reporter_name)[0] if parse_name(reporter_name) else reporter_name

        print(f"  {clean_name} - {art['title'][:30]} ({date_str})")

        if clean_name:
            results.append({
                "title": art["title"],
                "url": art["url"],
                "reporters": [clean_name],
                "date": date_str,
                "category": art["category"],
                "source": "hankyung",
            })
    print(f"  총 {len(results)}개 기사 수집 완료")
    return results


# ════════════════════════════════════════
# 서울경제 (sedaily.com 마켓시그널)
# ════════════════════════════════════════
def fetch_seoul(pages=5):
    """서울경제 마켓시그널부 기자별 프로필 페이지에서 직접 수집

    JS 동적 로딩으로 인해 market 섹션 페이지에서 최신 기사가 안 잡히는 문제 해결.
    마켓시그널부 기자 ID 목록에서 직접 기사를 수집한다.
    """
    from datetime import timedelta
    cutoff_s = str(date.today() - timedelta(days=5))
    print(f"\n[서울경제] 마켓시그널부 기자 프로필 기반 수집 (최근 30일, {cutoff_s} 이후)")

    # 서울경제 마켓시그널부 기자 ID 목록 (확인된 기자들)
    # sedaily.com/subscription/reporter/{ID}
    SEOUL_REPORTERS = {
        "211068": "윤지영",
        "211004": "김남균",
        "221036": "이충희",
        "210849": "심우일",
        "211063": "고병기",
        "221028": "김정욱",
        "211055": "서일범",
        "221018": "박성규",
        "221022": "이완기",
        "220018": "황정원",
        "221026": "조양준",
        "221027": "김현진",
        "210851": "박경훈",
    }

    articles = []
    for rid, rname in SEOUL_REPORTERS.items():
        profile_url = f"https://www.sedaily.com/subscription/reporter/{rid}"
        print(f"  기자 프로필 수집: {rname} ({rid})")
        for page in range(1, pages + 1):
            url = f"{profile_url}?page={page}" if page > 1 else profile_url
            r = safe_get(url, referer="https://www.sedaily.com/")
            if not r:
                break
            soup = BeautifulSoup(r.text, "html.parser")
            raw_links = list(set([
                a.get("href", "") for a in soup.find_all("a")
                if re.search(r"/article/\d+", a.get("href", ""))
            ]))
            links = []
            for link in raw_links:
                if link.startswith("//"):
                    link = "https:" + link
                elif link.startswith("/"):
                    link = "https://www.sedaily.com" + link
                elif not link.startswith("http"):
                    continue
                links.append(link.split("?")[0])
            links = list(set(links))
            print(f"    페이지 {page}: {len(links)}개")
            for link in links:
                articles.append({"url": link, "title": "", "reporter": rname, "source": "site"})
            if len(links) == 0:
                break
            time.sleep(random.uniform(1.0, 1.5))

    seen, unique = set(), []
    for a in articles:
        if a["url"] not in seen:
            seen.add(a["url"])
            unique.append(a)

    results = []
    for i, art in enumerate(unique):
        r = safe_get(art["url"], referer="https://www.sedaily.com/")
        if not r:
            continue
        soup = BeautifulSoup(r.text, "html.parser")

        # 섹션
        section_meta = soup.find("meta", {"property": "article:section"})
        section = section_meta.get("content", "") if section_meta else ""

        NON_MARKET_SECTIONS = ("오피니언", "사설", "정치", "사회", "문화", "스포츠", "라이프")
        if section and any(s in section for s in NON_MARKET_SECTIONS):
            print(f"  [{i+1}/{len(unique)}] SKIP [{section}]")
            time.sleep(0.1)
            continue

        # 날짜 체크
        date_meta_check = soup.find("meta", {"property": "article:published_time"})
        date_check = date_meta_check.get("content", "")[:10] if date_meta_check else ""
        if date_check and date_check < cutoff_s:
            print(f"  [{i+1}/{len(unique)}] 날짜 초과 ({date_check}) - 건너뜀")
            continue

        # 기자 이름: 기사 내 프로필 링크 우선, 없으면 프로필 페이지에서 가져온 이름 사용
        reporter_links = soup.find_all("a", href=re.compile(r"sedaily\.com/subscription/reporter/\d+"))
        reporters = []
        for rl in reporter_links:
            rname = rl.get_text(strip=True).replace("기자", "").strip()
            if rname and len(rname) >= 2:
                reporters.append(rname)

        if not reporters:
            reporters = [art["reporter"]]

        title_meta = soup.find("meta", {"property": "og:title"})
        title = title_meta.get("content", "") if title_meta else art["url"]

        date_str = date_check

        print(f"  [{i+1}/{len(unique)}] {reporters} [{section}] - {title[:25]}")

        if reporters:
            results.append({"title": title, "url": art["url"],
                            "reporters": reporters, "date": date_str,
                            "category": section or "마켓시그널", "source": "site"})
        time.sleep(random.uniform(1.0, 2.0))
    return results


# ════════════════════════════════════════
# 파이낸셜뉴스 (fnnews.com)
# ════════════════════════════════════════
def fetch_fn(pages=5):
    """파이낸셜뉴스 - 자체 증권 섹션 직접 수집 (Naver 의존 제거)"""
    from datetime import timedelta
    cutoff_fn = str(date.today() - timedelta(days=5))
    print(f"\n[파이낸셜뉴스] 증권 섹션 직접 수집 (최근 30일, {cutoff_fn} 이후)")

    articles = []
    for page in range(1, pages + 1):
        url = f"https://www.fnnews.com/section/002001000?page={page}" if page > 1 else "https://www.fnnews.com/section/002001000"
        r = safe_get(url, referer="https://www.fnnews.com/")
        if not r:
            break
        soup = BeautifulSoup(r.text, "html.parser")
        found = 0
        stop = False
        for a in soup.find_all("a", href=re.compile(r"fnnews\.com/news/\d+")):
            href = a.get("href", "")
            title = a.get_text(strip=True)
            if not href or not title or len(title) < 5:
                continue
            if not href.startswith("http"):
                href = "https://www.fnnews.com" + href
            articles.append({"url": href.split("?")[0], "title": title})
            found += 1
        print(f"  페이지 {page}: {found}개 (누적 {len(articles)}개)")
        if stop:
            break
        time.sleep(random.uniform(1.0, 1.5))

    seen, unique = set(), []
    for a in articles:
        if a["url"] not in seen:
            seen.add(a["url"])
            unique.append(a)

    print(f"  총 {len(unique)}개 고유 기사 처리 시작")
    results = []
    for i, art in enumerate(unique):
        r = safe_get(art["url"], referer="https://www.fnnews.com/")
        if not r:
            continue
        soup = BeautifulSoup(r.text, "html.parser")

        # 기자 이름: article:author 메타
        name = ""
        nm = soup.find("meta", {"property": "article:author"})
        if nm:
            name = nm.get("content", "").replace("기자", "").strip()

        # 날짜
        date_str = ""
        date_meta = soup.find("meta", {"property": "article:published_time"})
        if date_meta:
            date_str = date_meta.get("content", "")[:10]
        if date_str and date_str < cutoff_fn:
            print(f"  [{i+1}/{len(unique)}] 날짜 초과 ({date_str}) - 건너뜀")
            continue

        # 섹션
        cat = "증권"
        section_meta = soup.find("meta", {"property": "article:section"})
        if section_meta:
            cat = section_meta.get("content", cat)

        # reporteronview 링크 → 부서 확인
        dept = "확인필요"
        reporter_link = soup.find("a", href=re.compile(r"/reporteronview/\d+"))
        if reporter_link:
            rid = re.search(r"/reporteronview/(\d+)", reporter_link["href"])
            if rid:
                aid = rid.group(1)
                if aid in author_org_cache:
                    dept = author_org_cache[aid]
                else:
                    pr = safe_get(f"https://www.fnnews.com/reporteronview/{aid}", referer="https://www.fnnews.com/")
                    if pr:
                        pt = pr.text
                        if "증권부" in pt or "증권" in pt[:500]:
                            dept = "증권부"
                        elif "생활경제" in pt or "산업" in pt or "정치" in pt or "사회" in pt:
                            dept = "기타"
                        else:
                            dept = "확인필요"
                    author_org_cache[aid] = dept
                time.sleep(random.uniform(0.5, 1.0))

        clean_name = parse_name(name)[0] if parse_name(name) else name
        print(f"  [{i+1}/{len(unique)}] {clean_name} ({dept}) - {art['title'][:25]}")

        if clean_name and dept in ("증권부", "확인필요"):
            results.append({"title": art["title"], "url": art["url"],
                            "reporters": [clean_name], "date": date_str,
                            "category": cat, "source": "fnnews"})
        time.sleep(random.uniform(1.0, 2.0))
    return results


# ════════════════════════════════════════
# 머니투데이 (mt.co.kr)
# ════════════════════════════════════════
def fetch_mt(pages=5):
    """머니투데이 증권 섹션 수집"""
    from datetime import timedelta
    cutoff_mt = str(date.today() - timedelta(days=5))
    print("\n[머니투데이] mt.co.kr/stock 수집")
    articles = []
    # 서브섹션별 수집 (페이지네이션 없이 각 섹션 페이지 수집)
    sections = [
        "https://www.mt.co.kr/stock/",
        "https://www.mt.co.kr/stock/marketnews",
        "https://www.mt.co.kr/stock/stocknews",
        "https://www.mt.co.kr/stock/invest",
    ]
    for sec_url in sections:
        for page in range(1, pages + 1):
            url = f"{sec_url}?page={page}" if page > 1 else sec_url
            r = safe_get(url, referer="https://www.mt.co.kr/")
            if not r:
                break
            soup = BeautifulSoup(r.text, "html.parser")
            found = 0
            for a in soup.find_all("a"):
                href = a.get("href", "")
                # 기사 URL 패턴: /stock/YYYY/MM/DD/기사ID
                if re.search(r"mt\.co\.kr/stock/\d{4}/\d{2}/\d{2}/\d+", href):
                    articles.append({"url": href.split("?")[0], "title": a.get_text(strip=True), "source": "site"})
                    found += 1
            print(f"  [{sec_url.split('/')[-1] or 'stock'}] 페이지 {page}: {found}개 (누적 {len(articles)}개)")
            if found == 0:
                break
            time.sleep(random.uniform(1.0, 1.5))

    seen, unique = set(), []
    for a in articles:
        if a["url"] not in seen:
            seen.add(a["url"])
            unique.append(a)

    results = []
    for i, art in enumerate(unique):
        r = safe_get(art["url"], referer="https://www.mt.co.kr/stock")
        if not r:
            continue
        soup = BeautifulSoup(r.text, "html.parser")

        # 기자 이름
        name_meta = soup.find("meta", {"name": "author"})
        name = name_meta.get("content", "").replace("기자","").strip() if name_meta else ""

        # 기자 프로필 URL (article:author에 직접 포함)
        org = "확인필요"
        author_meta = soup.find("meta", {"property": "article:author"})
        if author_meta:
            author_url = author_meta.get("content", "")
            rid = re.search(r"/reporter/(\d+)", author_url)
            if rid:
                aid = rid.group(1)
                if aid in author_org_cache:
                    org = author_org_cache[aid]
                else:
                    pr = safe_get(f"https://www.mt.co.kr/reporter/{aid}", referer="https://www.mt.co.kr/")
                    if pr:
                        pt = pr.text
                        if "증권부" in pt:
                            org = "증권부"
                        elif "증권시장부" in pt:
                            org = "증권시장부"
                        else:
                            org = "기타"
                    author_org_cache[aid] = org
                time.sleep(random.uniform(0.5, 1.0))

        title_meta = soup.find("meta", {"property": "og:title"})
        title = title_meta.get("content", "") if title_meta else art["url"]

        date_meta = soup.find("meta", {"property": "article:published_time"})
        date_str = date_meta.get("content", "")[:10] if date_meta else ""

        # 날짜 체크
        from datetime import timedelta
        cutoff_mt = str(date.today() - timedelta(days=5))
        if date_str and date_str < cutoff_mt:
            print(f"  [{i+1}/{len(unique)}] 날짜 초과 ({date_str}) - 수집 중단")
            break

        clean_name = parse_name(name)[0] if parse_name(name) else name
        print(f"  [{i+1}/{len(unique)}] {clean_name} ({org}) - {title[:25]}")

        if clean_name:
            results.append({"title": title, "url": art["url"],
                            "reporters": [clean_name], "date": date_str,
                            "category": "증권", "source": "site", "org": org})
        time.sleep(random.uniform(1.0, 2.0))
    return results


# ════════════════════════════════════════
# 이데일리 (edaily.co.kr)
# ════════════════════════════════════════
def fetch_edaily(pages=5):
    """이데일리 증권 섹션 수집 - 날짜별 URL 방식"""
    from datetime import timedelta
    cutoff_ed_dt = date.today() - timedelta(days=5)
    print(f"\n[이데일리] articles/stock/stock/날짜 수집 (최근 5일)")
    articles = []
    # 날짜별로 수집 (최근 5일)
    for d in range(5):
        target = date.today() - timedelta(days=d)
        url = f"https://www.edaily.co.kr/articles/stock/stock/{target.strftime('%Y%m%d')}"
        r = safe_get(url, referer="https://www.edaily.co.kr/")
        if not r:
            continue
        soup = BeautifulSoup(r.text, "html.parser")
        raw_links = list(set([
            a.get("href", "") for a in soup.find_all("a")
            if re.search(r"/News/Read\?newsId=\d+", a.get("href", ""))
            and "mediaCodeNo=257" in a.get("href", "")
        ]))
        links = []
        for link in raw_links:
            if link.startswith("//"):
                link = "https:" + link
            elif link.startswith("/"):
                link = "https://www.edaily.co.kr" + link
            if link.startswith("http://") or link.startswith("https://"):
                links.append(link)
        links = list(set(links))
        print(f"  {target}: {len(links)}개")
        for link in links:
            articles.append({"url": link, "title": "", "source": "site"})
        time.sleep(random.uniform(0.5, 1.0))

    seen, unique = set(), []
    for a in articles:
        if a["url"] not in seen:
            seen.add(a["url"])
            unique.append(a)

    results = []
    for i, art in enumerate(unique):
        r = safe_get(art["url"], referer="https://www.edaily.co.kr/")
        if not r:
            continue
        soup = BeautifulSoup(r.text, "html.parser")

        # 기자 이름 및 부서 추출
        reporters = []
        dept = ""

        # 1) jid= 링크에서 기자 이름 + jid 추출 (byline 클래스 없이 직접 탐색)
        byline_names = []
        byline_jids = []
        for a in soup.find_all("a", href=re.compile(r"jroom/main\?jid=")):
            href = a.get("href", "")
            jid_m = re.search(r"jid=(\w+)", href)
            nm = a.get_text(strip=True).replace("기자","").replace("구독","").strip()
            if nm and jid_m and len(nm) >= 2 and len(nm) <= 5:
                if nm not in byline_names:
                    byline_names.append(nm)
                    byline_jids.append(jid_m.group(1))

        # 2) ld+json fallback (파싱 성공 시)
        if not byline_names:
            script = soup.find("script", {"type": "application/ld+json"})
            if script:
                try:
                    import json as j
                    data = j.loads(script.string)
                    for author in data.get("author", []):
                        if author.get("@type") == "Person":
                            n = author.get("name", "").replace("기자","").strip()
                            jurl = author.get("url", "")
                            jid_m = re.search(r"jid=(\w+)", jurl)
                            if n and jid_m:
                                byline_names.append(n)
                                byline_jids.append(jid_m.group(1))
                except Exception:
                    pass

        # 3) 부서 확인
        for idx, nm in enumerate(byline_names):
            jid_key = byline_jids[idx] if idx < len(byline_jids) else None
            if jid_key:
                if jid_key not in author_org_cache:
                    pr = safe_get(f"https://www.edaily.co.kr/jroom/main?jid={jid_key}", referer="https://www.edaily.co.kr/")
                    if pr:
                        pt = pr.text
                        if "증권시장부" in pt:
                            author_org_cache[jid_key] = "증권시장부"
                        elif "증권부" in pt:
                            author_org_cache[jid_key] = "증권부"
                        else:
                            author_org_cache[jid_key] = "기타"
                    time.sleep(random.uniform(0.5, 1.0))
                dept = author_org_cache.get(jid_key, "기타")
                if dept in ("증권시장부", "증권부"):
                    reporters.append(nm)
            else:
                # jid 없으면 이름만 추가 (부서 미확인)
                reporters.append(nm)
                dept = "미확인"

        title_meta = soup.find("meta", {"property": "og:title"})
        title = title_meta.get("content", "") if title_meta else art["url"]

        date_meta = soup.find("meta", {"property": "article:published_time"})
        date_str = date_meta.get("content", "")[:10] if date_meta else ""

        clean_reporters = [parse_name(n)[0] if parse_name(n) else n for n in reporters]
        clean_reporters = [n for n in clean_reporters if n]

        # 날짜 체크
        from datetime import timedelta
        cutoff_ed = str(date.today() - timedelta(days=5))
        if date_str and date_str < cutoff_ed:
            print(f"  [{i+1}/{len(unique)}] 날짜 초과 ({date_str}) - 수집 중단")
            break

        print(f"  [{i+1}/{len(unique)}] {clean_reporters} [{dept}] - {title[:25]}")

        if clean_reporters:
            results.append({"title": title, "url": art["url"],
                            "reporters": clean_reporters, "date": date_str,
                            "category": "증권", "source": "site"})
        time.sleep(random.uniform(1.0, 2.0))
    return results


# ════════════════════════════════════════
# 이투데이 (etoday.co.kr)
# ════════════════════════════════════════
def fetch_etoday(pages=5):
    """이투데이 마켓 섹션 수집"""
    print("\n[이투데이] etoday.co.kr/market 수집")
    articles = []
    for page in range(1, pages + 1):
        url = f"https://www.etoday.co.kr/market?page={page}"
        r = safe_get(url, referer="https://www.etoday.co.kr/")
        if not r:
            continue
        soup = BeautifulSoup(r.text, "html.parser")
        links = []
        for a in soup.find_all("a"):
            href = a.get("href", "")
            if "/news/view/" not in href:
                continue
            title = a.get_text(strip=True)
            if title and len(title) > 5:
                full_url = href.split("?")[0]
                links.append({"url": full_url, "title": title, "source": "site"})
        seen_page = set()
        for art in links:
            if art["url"] not in seen_page:
                seen_page.add(art["url"])
                articles.append(art)
        print(f"  페이지 {page}: {len(links)}개")
        time.sleep(random.uniform(1.0, 2.0))

    seen, unique = set(), []
    for a in articles:
        if a["url"] not in seen:
            seen.add(a["url"])
            unique.append(a)

    results = []
    for i, art in enumerate(unique):
        r = safe_get(art["url"], referer="https://www.etoday.co.kr/market")
        if not r:
            continue
        soup = BeautifulSoup(r.text, "html.parser")

        # 섹션 확인 (마켓만 포함)
        section_meta = soup.find("meta", {"property": "article:section"})
        section = section_meta.get("content", "") if section_meta else ""

        if section not in ("마켓", "공시", "시황", "시세", "장외/IPO", "특징주", "투자전략", "채권/펀드", "환율", "국제시황"):
            print(f"  [{i+1}/{len(unique)}] SKIP [{section}]")
            time.sleep(0.1)
            continue

        # dd:author property로 기자 이름
        reporters = []
        dd = soup.find("meta", {"property": "dd:author"})
        if dd:
            name = dd.get("content", "").strip()
            if name and 2 <= len(name) <= 4:
                reporters = [name]

        date_meta = soup.find("meta", {"property": "article:published_time"})
        date_str = date_meta.get("content", "")[:10] if date_meta else ""

        title_meta = soup.find("meta", {"property": "og:title"})
        title = title_meta.get("content", art["title"]) if title_meta else art["title"]

        # 날짜 체크
        from datetime import timedelta
        cutoff_et = str(date.today() - timedelta(days=5))
        if date_str and date_str < cutoff_et:
            print(f"  [{i+1}/{len(unique)}] 날짜 초과 ({date_str}) - 수집 중단")
            break

        print(f"  [{i+1}/{len(unique)}] {reporters} [{section}] - {title[:25]}")

        if reporters:
            results.append({"title": title, "url": art["url"],
                            "reporters": reporters, "date": date_str,
                            "category": section, "source": "site"})
        time.sleep(random.uniform(1.0, 2.0))
    return results


# ════════════════════════════════════════
# 공통: 기자별 통계 집계
# ════════════════════════════════════════
def aggregate(articles):
    stats = defaultdict(lambda: {"count": 0, "articles": [], "categories": defaultdict(int), "recent_date": ""})
    for art in articles:
        for rep in art.get("reporters", []):
            if not rep or len(rep) < 2:
                continue
            stats[rep]["count"] += 1
            stats[rep]["articles"].append({"title": art["title"], "url": art["url"], "date": art.get("date","")})
            if art.get("category"):
                stats[rep]["categories"][art["category"]] += 1
            if art.get("date","") > stats[rep]["recent_date"]:
                stats[rep]["recent_date"] = art.get("date","")

    return sorted([{
        "name": n,
        "article_count": s["count"],
        "recent_articles": s["articles"][-5:],
        "top_categories": dict(sorted(s["categories"].items(), key=lambda x: -x[1])[:3]),
        "recent_date": s["recent_date"],
    } for n, s in stats.items()], key=lambda x: -x["article_count"])


FETCH_FUNCS = {
    "mk": fetch_mk,
    "hk": fetch_hk_naver,
    "seoul": fetch_seoul,
    "fn": fetch_fn,
    "mt": fetch_mt,
    "edaily": fetch_edaily,
    "etoday": fetch_etoday,
}

MEDIA_NAMES = {
    "mk": "매일경제", "hk": "한국경제", "seoul": "서울경제",
    "fn": "파이낸셜뉴스", "mt": "머니투데이", "edaily": "이데일리", "etoday": "이투데이"
}


def collect(media_key, pages=5):
    print(f"\n{'='*55}")
    print(f"수집 시작: {MEDIA_NAMES[media_key]} ({pages}페이지)")
    print(f"{'='*55}")

    articles = FETCH_FUNCS[media_key](pages)
    reporters = aggregate(articles)

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cache_data = {
        "reporters": reporters,
        "articles": articles[-100:],
        "last_updated": now,
        "date": str(date.today()),
    }
    cache_file = os.path.join(CACHE_DIR, f"{media_key}.json")
    with open(cache_file, "w", encoding="utf-8") as f:
        import json
        json.dump(cache_data, f, ensure_ascii=False, indent=2)

    print(f"\n✅ 완료! {len(reporters)}명 기자")
    print(f"   상위 기자: {[r['name'] for r in reporters[:10]]}")
    return reporters


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="경제지 증권부 기자 수집기")
    parser.add_argument("--media", help="매체 키 (mk/hk/seoul/fn/mt/edaily/etoday)")
    parser.add_argument("--all", action="store_true", help="전체 매체 수집")
    parser.add_argument("--pages", type=int, default=5, help="수집 페이지 수 (기본: 5)")
    args = parser.parse_args()

    if args.all:
        print("전체 언론사 수집 시작!")
        for key in FETCH_FUNCS:
            collect(key, args.pages)
        print("\n모든 수집 완료!")
    elif args.media:
        if args.media not in FETCH_FUNCS:
            print(f"오류: '{args.media}'는 유효하지 않습니다.")
            print(f"사용 가능: {list(FETCH_FUNCS.keys())}")
        else:
            collect(args.media, args.pages)
    else:
        print("사용법:")
        print("  python collect.py --media mk --pages 5")
        print("  python collect.py --all --pages 5")
        print(f"\n사용 가능한 매체: {list(FETCH_FUNCS.keys())}")
