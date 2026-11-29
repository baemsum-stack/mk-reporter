import requests
from bs4 import BeautifulSoup

headers = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
    'Referer': 'https://www.edaily.co.kr/'
}

r = requests.get('https://www.edaily.co.kr/jroom/main?jid=gold', headers=headers)
print('status:', r.status_code)
soup = BeautifulSoup(r.text, 'html.parser')
print(soup.get_text()[:600])