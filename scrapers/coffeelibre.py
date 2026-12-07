"""커피 리브레 — Cafe24.
2026-12 개편: 생두가 옛 '생두소분' 카테고리(57, 지금은 빈 페이지)에서 상단 메뉴
'생두'(cate_no=48)로 옮겨졌다. 상품 URL 도 /product/<slug>/<product_no>/category/48/
형태라 product_no 는 그대로이고, 옛 SKU 와 이어진다.
Most items often show SOLDOUT — the bot will alert when fresh stock comes in.
"""
from scrapers.base import Cafe24Scraper


class CoffeeLibreScraper(Cafe24Scraper):
    name = "libre"
    supplier_name = "커피 리브레"
    base = "https://coffeelibre.kr"
    cate_nos = (48,)
    # 사이드바 추천 상품(원두, 드립백 등) 섞임 방지: 생두 카테고리 링크만
    url_must_contain = ("/category/48/",)
    default_unit_g = 1000   # 모든 상품이 1kg 단위
