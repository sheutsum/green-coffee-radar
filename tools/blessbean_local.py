"""Hourly local BlessBean alerts. Keep baseline and delivery state outside the repo."""
import os
import sqlite3
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.blessbean_alert import claim
from core.notify import TG_CHAT, TG_TOKEN
from scrapers.youngcart import BlessBeanScraper


def main():
    if not TG_CHAT or not TG_TOKEN:
        raise RuntimeError("Missing Telegram configuration")
    folder = Path(os.environ["LOCALAPPDATA"]) / "GreenCoffeeRadar"
    folder.mkdir(exist_ok=True)
    scraper = BlessBeanScraper()
    scraper.max_retries = 0
    products = scraper.fetch()
    if not products:
        raise RuntimeError("Empty BlessBean catalog")
    with sqlite3.connect(folder / "blessbean.sqlite") as db:
        db.execute("CREATE TABLE IF NOT EXISTS seen (sku TEXT PRIMARY KEY)")
        if not db.execute("SELECT 1 FROM seen LIMIT 1").fetchone():
            db.executemany("INSERT INTO seen VALUES (?)", [(p.sku,) for p in products])
            print("Baseline:", len(products))
            return
        for p in products:
            if db.execute("SELECT 1 FROM seen WHERE sku=?", (p.sku,)).fetchone():
                continue
            if not claim(p.sku):
                db.execute("INSERT INTO seen VALUES (?)", (p.sku,))
                db.commit()
                continue
            resp = httpx.post(f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage",
                              json={"chat_id": TG_CHAT, "text": f"블레스빈 신상\n{p.name}\n{p.url}"}, timeout=20)
            if resp.status_code != 200 or not resp.json().get("ok"):
                raise RuntimeError(f"Telegram delivery failed: HTTP {resp.status_code}")
            db.execute("INSERT INTO seen VALUES (?)", (p.sku,))
            db.commit()
    print("Checked:", len(products))


if __name__ == "__main__":
    main()
