"""Suspend active licenses whose licensee starts with UAT-. Does not print license keys."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8787"


def main() -> None:
    suspended = 0
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto(f"{BASE}/console/licenses")
        page.fill("#q", "UAT-")
        page.select_option("#status", "active")
        page.wait_for_load_state("networkidle")
        hrefs: list[str] = []
        while True:
            hrefs.extend(page.locator("tbody tr a").evaluate_all("els => els.map(e => e.getAttribute('href'))"))
            nxt = page.locator("a.page-link:has-text('次へ')")
            if nxt.count() == 0 or "disabled" in (nxt.locator("xpath=..").get_attribute("class") or ""):
                break
            nxt.click()
            page.wait_for_load_state("networkidle")
        for href in hrefs:
            page.goto(BASE + href)
            if page.locator("button:has-text('停止する')").count() == 0:
                continue
            page.click("button:has-text('停止する')")
            page.wait_for_load_state("networkidle")
            page.click("form button:has-text('停止する')")
            page.wait_for_load_state("networkidle")
            if "停止中" in page.locator("dl").inner_text():
                suspended += 1
        browser.close()
    print(f"suspended={suspended}")


if __name__ == "__main__":
    main()
