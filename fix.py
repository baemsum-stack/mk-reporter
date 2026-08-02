with open('scraper.py', 'r', encoding='utf-8') as f:
    c = f.read()

old = '    # 1. property 속성 메타태그에서 기자 이름 추출 (이투데이 전용)'
new = '    # 1. dd:author property 메타태그 (이투데이 전용)'

# fetch_detail_etoday 함수 전체 교체
import re
pattern = r'def fetch_detail_etoday\(url\):.*?return \{[^}]+\}'
replacement = '''def fetch_detail_etoday(url):
    r = safe_get(url, extra_headers={"Referer": "https://www.etoday.co.kr/market"})
    if not r:
        return {"reporters": [], "date": "", "category": "마켓"}
    soup = BeautifulSoup(r.text, "html.parser")

    reporters = []

    # property="dd:author" 로 기자 이름 추출
    dd_author = soup.find("meta", {"property": "dd:author"})
    if dd_author:
        name = dd_author.get("content", "").strip()
        if name and 2 <= len(name) <= 4:
            reporters = [name]

    # 못 찾으면 텍스트에서 추출
    if not reporters:
        full_text = soup.get_text()
        matches = re.findall(r"([가-힣]{2,4})\\s*기자", full_text[:3000])
        blacklist = {"이투데이","마켓","시황","특징","공시","채권","환율","증권","경제","금융","입력","수정"}
        reporters = list(set([m for m in matches if m not in blacklist]))

    date_el = soup.find("meta", {"property": "article:published_time"})
    date_str = date_el.get("content", "")[:10] if date_el else ""

    return {
        "reporters": reporters,
        "date": date_str,
        "category": "마켓",
    }'''

c = re.sub(pattern, replacement, c, flags=re.DOTALL)

with open('scraper.py', 'w', encoding='utf-8') as f:
    f.write(c)
print('완료')