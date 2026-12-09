from __future__ import annotations
import json
import os
import sys
import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Allow running from project root
sys.path.insert(0, str(Path(__file__).parent))

from core.blessbean_alert import claim
from core.state import connect, diff_and_record
from core.notify import send, DRY_RUN
from tools.build_feed import write_feed
from scrapers.momos import MomosScraper
from scrapers.coffeemeup import CoffeeMeUpScraper
from scrapers.coffeelibre import CoffeeLibreScraper
from scrapers.cobeans import CobeansScraper, AlmacieloScraper
from scrapers.blackroad import BlackRoadScraper
from scrapers.naver_smartstore import (
    MgpgScraper, VerdeTradeScraper, RyubeansScraper, ChBeanScraper,
    AyantuScraper, GimisaScraper,
)
from scrapers.sixshop import (
    CafeNogalesScraper, CompassCoffeeScraper, KoffeeRouteScraper,
    HankookCoffeeTradingScraper, UnicoCoffeeScraper, EthicoCoffeeScraper,
)
from scrapers.cafe24_shops import (
    SopexScraper, RnCScraper, NamusairoScraper, CoffeeSpellScraper,
)
from scrapers.godomall import (
    GscScraper, MiCoffeeScraper, WbeansScraper, RoyalCoffeeScraper,
    SewoongScraper,
)
from scrapers.makeshop import AsianBeanScraper
from scrapers.youngcart import BlessBeanScraper
from scrapers.shopify import FalconMicroScraper
from scrapers.imweb import DoanScraper

SCRAPERS = [
    MomosScraper(),
    CoffeeMeUpScraper(),
    CoffeeLibreScraper(),
    CobeansScraper(),
    BlackRoadScraper(),
    CafeNogalesScraper(),
    CompassCoffeeScraper(),
    # --- 2026-08 추가 ---
    SopexScraper(),
    RnCScraper(),
    NamusairoScraper(),
    CoffeeSpellScraper(),
    GscScraper(),
    MiCoffeeScraper(),
    WbeansScraper(),
    AsianBeanScraper(),
    AlmacieloScraper(),
    SewoongScraper(),
    BlessBeanScraper(),
    KoffeeRouteScraper(),
    HankookCoffeeTradingScraper(),
    UnicoCoffeeScraper(),
    EthicoCoffeeScraper(),
    FalconMicroScraper(),
    MgpgScraper(),
    VerdeTradeScraper(),
    RyubeansScraper(),
    ChBeanScraper(),
    AyantuScraper(),
    GimisaScraper(),
    # 2026-11-20 네이버(STOP) → 자사몰 doancompany.kr 이전
    DoanScraper(),
]

# 정기 수집에서 뺐지만 코드는 살아있는 스크레이퍼. 매 실행 errors 에 쌓이면
# 진짜 고장 신호가 묻히기 때문에 SCRAPERS 에서 뺐을 뿐, 차단이 풀렸는지는
# 자택(한국 IP)에서 `python tools/check_scrapers.py royal` 로 확인할 수 있어야
# 한다 — check_scrapers.py 가 이 목록까지 뒤진다. 200 이 나오면 SCRAPERS 로
# 되돌리면 된다. 사유는 README "클라우드에서만 막히는 곳" 참고.
#
# royal: 2026-08-02부터 Actions 러너에서 호스트 전체 403 (상점주 IP 차단)
BLOCKED = [
    RoyalCoffeeScraper(),
]

DB_PATH = os.environ.get("RADAR_DB", "seen.sqlite")

# 2026-11-06 시험: 나머지는 20분마다, 이 곳들은 1시간마다만 친다. 네이버는 Referer
# 우회 하나로 버티는 중이라 요청을 늘리면 막힐 수 있고, falcon(Cloudflare 지문 차단)과
# blessbean(IP 차단)은 자주 쳐봐야 차단만 굳는다. 건너뛴 회차엔 직전 피드에서 물려온다.
SLOW = {"mgpg", "verde", "ryubeans", "chbean", "ayantu", "gimisa", "falcon", "blessbean"}
SLOW_EVERY = timedelta(minutes=55)


def _slow_due(feed_path: Path = Path("web/feed.json")) -> bool:
    try:
        at = json.loads(feed_path.read_text(encoding="utf-8")).get("slow_at")
        return datetime.now(timezone.utc) - datetime.fromisoformat(at) >= SLOW_EVERY
    except Exception:
        return True


def main() -> int:
    print(f"Mode: {'DRY-RUN (no Telegram)' if DRY_RUN else 'LIVE'}")
    print(f"DB:   {DB_PATH}")

    conn = connect(DB_PATH)
    total_new = 0
    all_products = []
    errors: list[str] = []
    skipped = [] if _slow_due() else sorted(SLOW)
    print(f"Tier: {'fast only (skip ' + ', '.join(skipped) + ')' if skipped else 'all'}")

    for scraper in SCRAPERS:
        if scraper.name in skipped:
            continue
        try:
            products = scraper.fetch()
        except Exception:
            print(f"\n!! {scraper.name} fetch failed:")
            traceback.print_exc()
            errors.append(scraper.name)
            continue

        if not products:
            # 예외 없이 0개 = 사이트 개편으로 셀렉터가 헛도는 경우. 조용히
            # 피드에서 사라지는 게 제일 나쁘므로 에러로 표시한다.
            print(f"{scraper.name}: 0 products — layout changed?")
            errors.append(scraper.name)
            continue

        baseline = scraper.name == "mgpg" and not conn.execute(
            "SELECT 1 FROM seen WHERE sku LIKE 'mgpg:%' LIMIT 1"
        ).fetchone()
        new = diff_and_record(conn, products)
        if baseline:
            new = []
        print(f"{scraper.name}: {len(products):3d} total, {len(new):3d} new")
        total_new += len(new)
        all_products.extend(products)

        for p in new:
            if scraper.name != "blessbean" or DRY_RUN or claim(p.sku):
                send(p)

    # Snapshot the full catalog for the PWA. Done after diff_and_record so
    # first_seen timestamps for brand-new SKUs are already in the DB.
    feed_path = write_feed(all_products, errors, skipped=skipped)
    print(f"\nDone. {total_new} new product(s) announced. "
          f"Feed: {len(all_products)} products -> {feed_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
