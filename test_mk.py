import requests
from bs4 import BeautifulSoup

headers_hk = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
    'Referer': 'https://www.hankyung.com/'
}

r = requests.get('https://www.hankyung.com/reporter/2280', headers=headers_hk)
soup = BeautifulSoup(r.text, 'html.parser')
print(soup.get_text()[:400])