"""Playwright scraper for the BIOSFERA online pharmacy (biosfera.kz).

biosfera.kz is a Next.js single-page application. The product grid is drawn
in the browser from JSON returned by the backend (back.biosfera.kz), and a
"Ваш город" (your city) dialog appears on first load. A plain HTTP request
for the HTML gets no products, so the scraper:

1. starts headless Chromium with Playwright and grants geolocation (Almaty);
2. opens the medicines catalog and confirms the city dialog ("Да");
3. scrolls the page so the lazy-loaded product cards render;
4. paginates the same backend endpoint the page uses, called from inside the
   browser context, so it carries the session's cookies, origin and headers;
5. saves every raw product object to data/raw_products.json.
"""
from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone

from playwright.sync_api import TimeoutError as PWTimeout
from playwright.sync_api import sync_playwright

from src import config

log = logging.getLogger(__name__)

# Runs inside the page, so the request has the browser's origin and cookies.
FETCH_PAGE_JS = """
async ({url}) => {
    const r = await fetch(url, {headers: {"Accept": "application/json"}});
    if (!r.ok) { return {error: r.status}; }
    return await r.json();
}
"""


def _confirm_city(page) -> None:
    """Close the 'Ваш город Алматы?' dialog if it is shown."""
    for label in ("Да", "Yes"):
        try:
            btn = page.get_by_role("button", name=label, exact=True)
            btn.first.click(timeout=5_000)
            log.info("City dialog confirmed with '%s'", label)
            return
        except PWTimeout:
            continue
        except Exception as exc:  # noqa: BLE001 - dialog is optional
            log.debug("City button '%s' not clickable: %s", label, exc)
    log.info("No city dialog shown")


def _scroll(page, steps: int = 6) -> None:
    """Scroll down to trigger lazy-loaded product cards."""
    for _ in range(steps):
        page.mouse.wheel(0, 2500)
        page.wait_for_timeout(700)


def scrape(target: int = config.TARGET_RAW, page_size: int = config.PAGE_SIZE) -> list[dict]:
    """Collect raw product dicts from the catalog and write them to RAW_JSON."""
    products: list[dict] = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=config.HEADLESS)
        context = browser.new_context(
            locale="ru-RU",
            geolocation=config.GEOLOCATION,
            permissions=["geolocation"],
            viewport={"width": 1366, "height": 900},
        )
        page = context.new_page()
        page.set_default_timeout(config.NAV_TIMEOUT_MS)

        log.info("Opening %s", config.CATALOG_URL)
        page.goto(config.CATALOG_URL, wait_until="domcontentloaded")
        _confirm_city(page)
        page.wait_for_load_state("networkidle")
        _scroll(page)

        cards = page.locator("a[href*='/product/']").count()
        log.info("Rendered product links on the first screen: %d", cards)

        api_total = None
        for page_no in range(1, config.MAX_PAGES + 1):
            url = (f"{config.API_URL}?category={config.CATEGORY_SLUG}"
                   f"&page={page_no}&limit={page_size}")
            data = None
            for attempt in range(1, 4):
                data = page.evaluate(FETCH_PAGE_JS, {"url": url})
                if data and "error" not in data:
                    break
                log.warning("Page %d attempt %d failed: %s", page_no, attempt, data)
                time.sleep(2 * attempt)
            if not data or "error" in data:
                log.error("Giving up on page %d", page_no)
                break

            batch = data.get("products", [])
            api_total = data.get("totalCount", api_total)
            if not batch:
                log.info("Page %d is empty, stopping", page_no)
                break
            products.extend(batch)
            log.info("Page %d: +%d products (collected %d / api total %s)",
                     page_no, len(batch), len(products), api_total)
            if len(products) >= target:
                break
            page.wait_for_timeout(400)  # be polite to the server

        browser.close()

    scraped_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for p in products:
        p["_scraped_at"] = scraped_at
        p["_category"] = config.CATEGORY_SLUG

    config.RAW_JSON.write_text(json.dumps(products, ensure_ascii=False, indent=2),
                               encoding="utf-8")
    log.info("Saved %d raw products to %s", len(products), config.RAW_JSON)
    return products


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    scrape()
