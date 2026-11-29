import requests
from bs4 import BeautifulSoup

headers = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
    'Referer': 'https://www.etoday.co.kr/'
}

r = requests.get('https://www.etoday.co.kr/reporter?eid=shj0509', headers=headers)
soup = BeautifulSoup(r.text, 'html.parser')
html = r.text

for kw in ['마켓', '증권', '부서', '소속', 'department']:
    idx = html.find(kw)
    if idx > 0:
        print(f'[{kw}]:', html[idx-50:idx+100])
        print()