"""End-to-end walkthrough of Echo in a real browser (Playwright).

Opens the app as each role, visits every page, opens a gap, and fails if any page shows an error.
It also times each page switch, so the same script works as a smoke test and a speed check.

    pip install playwright && playwright install chromium
    python tests/e2e_walkthrough.py                                   # local app on :8501
    python tests/e2e_walkthrough.py --url https://echo-loop.streamlit.app
    python tests/e2e_walkthrough.py --video videos/                   # also records the walkthrough
"""
import argparse
import asyncio
import sys
import time

from playwright.async_api import async_playwright

ROLES = ["Customer Success", "Product", "RevOps"]   # same order as the entry screen
PAGES = ["Overview", "Product gaps", "Accounts", "Updates", "How Echo works", "Admin"]
SETTLED = """() => !document.querySelector('[data-testid="stMain"] [data-stale="true"]')"""


async def app_frame(page, timeout=180):
    """The frame that holds the app. Streamlit Cloud wraps apps in an iframe and may show a wake-up screen."""
    end = time.time() + timeout
    while time.time() < end:
        for fr in page.frames:
            try:
                wake = fr.get_by_role("button", name="Yes, get this app back up!")
                if await wake.count():
                    await wake.first.click()
                if await fr.locator(".st-key-enter_btn button").count():
                    return fr
            except Exception:
                pass
        await asyncio.sleep(1)
    raise RuntimeError("The app did not load")


async def settle(fr, timeout=30):
    end = time.time() + timeout
    await asyncio.sleep(0.15)
    while time.time() < end:
        if await fr.evaluate(SETTLED):
            return
        await asyncio.sleep(0.05)


async def walk(browser, url, role_index, video_dir, results):
    ctx = await browser.new_context(viewport={"width": 1440, "height": 900},
                                    record_video_dir=video_dir, record_video_size={"width": 1440, "height": 900})
    page = await ctx.new_page()
    await page.goto(url)
    fr = await app_frame(page)
    await fr.locator(f".st-key-pick_{role_index} button").click()
    await fr.locator(".st-key-enter_btn button").click()
    await settle(fr)
    for name in PAGES:
        t0 = time.time()
        await fr.locator(f".st-key-navbtn_{name.replace(' ', '_')} button").click()
        await settle(fr)
        errors = await fr.locator('[data-testid="stException"]').count()
        results.append((ROLES[role_index], name, round(time.time() - t0, 2), errors))
        if name == "Product gaps":   # open the first gap from the table, then its Evidence tab
            t0 = time.time()
            await fr.locator('[data-testid="stDataFrame"]').first.click(position={"x": 16, "y": 52})
            await settle(fr)
            await fr.get_by_role("tab", name="Evidence").first.click()
            await settle(fr)
            errors = await fr.locator('[data-testid="stException"]').count()
            results.append((ROLES[role_index], "Gap detail", round(time.time() - t0, 2), errors))
    await ctx.close()


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:8501")
    ap.add_argument("--video", default=None, help="folder for a recording of each walkthrough")
    ap.add_argument("--headed", action="store_true")
    a = ap.parse_args()
    results = []
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=not a.headed)
        for i in range(len(ROLES)):
            await walk(browser, a.url, i, a.video, results)
        await browser.close()
    print(f"{'Role':<18}{'Page':<16}{'Seconds':>8}  Errors")
    for role, name, sec, err in results:
        print(f"{role:<18}{name:<16}{sec:>8}  {err}")
    switches = [r[2] for r in results]
    print(f"\n{len(results)} page switches · average {sum(switches) / len(switches):.2f}s · slowest {max(switches):.2f}s")
    failed = [r for r in results if r[3]]
    print("PASS" if not failed else f"FAIL: errors on {len(failed)} page(s)")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    asyncio.run(main())
