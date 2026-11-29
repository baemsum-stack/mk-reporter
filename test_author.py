import requests, re
from bs4 import BeautifulSoup

headers = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
    'Referer': 'https://www.mk.co.kr/'
}

def get_author_org(author_id):
    r = requests.get(f'https://www.mk.co.kr/author/{author_id}', headers=headers)
    if '매경AX' in r.text or '에이엑스' in r.text:
        return 'AX'
    return '본지'

r = requests.get('https://www.mk.co.kr/news/stock/12121903', headers=headers)
soup = BeautifulSoup(r.text, 'html.parser')
author_meta = soup.find('meta', {'property': 'article:author'})
author_url = author_meta.get('content', '') if author_meta else ''
author_id = re.search(r'/author/(\d+)', author_url)
if author_id:
    aid = author_id.group(1)
    org = get_author_org(aid)
    name_meta = soup.find('meta', {'name': 'author'})
    name = name_meta.get('content', '') if name_meta else ''
    print(f'기자: {name} / ID: {aid} / 소속: {org}')