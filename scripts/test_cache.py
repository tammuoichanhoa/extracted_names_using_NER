import requests
from bs4 import BeautifulSoup
req = requests.get('https://tuoitre.vn/vi-sao-can-bo-truong-dai-hoc-my-thuat-viet-nam-khieu-nai-cuon-sach-ve-lich-su-truong-20251119194056494.htm')
soup = BeautifulSoup(req.text, "lxml")
print(soup.prettify())