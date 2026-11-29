import requests
from bs4 import BeautifulSoup

headers = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
    'Referer': 'https://www.fnnews.com/'
}

r = requests.get('https://www.fnnews.com/news/202608091306318125', headers=headers)
soup = BeautifulSoup(r.text, 'html.parser')

# 기자 프로필 링크 찾기
links = [a for a in soup.find_all('a') if 'reporter' in a.get('href','').lower() or '배한글' in a.get_text()]
print('reporter links:', [(a.get('href'), a.get_text()[:20]) for a in links[:5]])

# 배한글 주변 HTML
html = r.text
idx = html.find('배한글')
print(html[idx-100:idx+300] if idx > 0 else 'NOT FOUND')