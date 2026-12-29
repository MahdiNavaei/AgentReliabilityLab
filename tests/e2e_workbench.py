"""Real Chromium journey and responsive screenshot evidence for the local workbench."""
from __future__ import annotations

import json
import sys
import tempfile
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

from agent_reliability_lab.core import make_case
from agent_reliability_lab.workbench import make_server


def main() -> None:
    output = Path(sys.argv[1] if len(sys.argv) > 1 else "artifacts")
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as store:
        server = make_server(store, port=0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        errors: list[str] = []
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch()
                page = browser.new_page(viewport={"width": 1440, "height": 980}, device_scale_factor=1)
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(f"http://127.0.0.1:{server.server_port}", wait_until="networkidle")
                assert page.get_by_role("main").count() == 1
                page.get_by_role("button", name="Create sample case").click()
                page.locator("#case-workspace:not([hidden])").wait_for()
                baseline_id = page.locator("#baseline-case").input_value()
                assert baseline_id
                page.get_by_role("button", name="Step 1, model, chat.completions").click()
                page.get_by_role("button", name="Run recorded replay").click()
                page.locator("#replay-result").wait_for()
                assert "Network used: no" in page.locator("#replay-result").inner_text()
                assert "shipped" in page.locator("#replay-result").inner_text()

                page.get_by_role("button", name="Create comparison sample").click()
                candidate_field = page.locator("#candidate-case")
                candidate_id = ""
                for _ in range(50):
                    candidate_id = candidate_field.input_value()
                    if candidate_id and candidate_id != baseline_id:
                        break
                    page.wait_for_timeout(100)
                assert candidate_id and candidate_id != baseline_id
                assert candidate_id and candidate_id != baseline_id
                page.get_by_role("tab", name="Compare").click()
                page.get_by_role("button", name="Compare cases").click()
                page.locator("#diff-result").wait_for()
                assert "First divergence at step 2" in page.locator("#diff-result").inner_text()

                page.get_by_role("tab", name="Policy").click()
                page.get_by_role("button", name="Evaluate observed trace").click()
                page.locator("#policy-result").wait_for()
                assert page.locator("#policy-result").inner_text().startswith("PASS")
                with page.expect_download() as download_info:
                    page.get_by_role("button", name="Download JSON report").click()
                download = download_info.value
                report_path = output / "workbench-policy-report.json"
                download.save_as(report_path)
                report = json.loads(report_path.read_text(encoding="utf-8"))
                assert report["status"] == "PASS"

                # Import hostile-looking but valid trace text and prove it stays inert in the DOM.
                inert_case = make_case([{
                    "boundary": "tool", "operation": "lookup_order",
                    "request": {"note": "<img id=\"trace-injection\" src=x onerror=alert(1)>"},
                    "response": {"status": "recorded"},
                }], source="synthetic-xss-check", provenance="synthetic")
                page.locator("#case-file").set_input_files({
                    "name": "inert.json", "mimeType": "application/json",
                    "buffer": json.dumps(inert_case).encode("utf-8"),
                })
                page.get_by_text("Case validated and imported", exact=False).wait_for()
                page.get_by_role("button", name="Step 1, tool, lookup_order").click()
                assert "trace-injection" in page.locator("#event-request").inner_text()
                assert page.locator("#event-request img").count() == 0

                # Keyboard focus is visible and native tab activation reaches the compare view.
                trace_tab = page.get_by_role("tab", name="Trace")
                trace_tab.focus()
                page.keyboard.press("Tab")
                focused_id = page.evaluate("document.activeElement.id")
                assert focused_id == "tab-compare", f"unexpected keyboard focus target: {focused_id}"
                outline = page.locator("#tab-compare").evaluate("(el) => getComputedStyle(el).outlineStyle")
                assert outline != "none", f"keyboard focus indicator missing: {outline}"
                page.keyboard.press("Enter")
                assert page.locator("#tab-compare").get_attribute("aria-selected") == "true"

                # Capture real application screenshots at the requested widths.
                page.get_by_role("button", name="Synthetic fixture, case " + baseline_id + ", 2 interactions").click()
                page.get_by_role("tab", name="Trace").click()
                page.get_by_role("button", name="Step 2, tool, lookup_order").click()
                for width, height in ((1440, 980), (1024, 900), (390, 844)):
                    page.set_viewport_size({"width": width, "height": height})
                    page.wait_for_timeout(100)
                    widths = page.evaluate("({viewport: innerWidth, document: document.documentElement.scrollWidth})")
                    assert widths["document"] <= widths["viewport"], f"horizontal overflow: {widths}"
                    page.screenshot(path=output / f"workbench-{width}.png", full_page=True)
                page.set_viewport_size({"width": 1440, "height": 980})
                page.get_by_role("tab", name="Compare").click()
                page.get_by_role("button", name="Compare cases").click()
                page.screenshot(path=output / "workbench-compare-1440.png", full_page=True)
                # Exercise the actual light theme and capture it at both extremes.
                page.get_by_role("tab", name="Trace").click()
                page.get_by_role("button", name="Use light theme").click()
                page.wait_for_timeout(250)
                assert page.locator("html").get_attribute("data-theme") == "light"
                assert page.get_by_role("button", name="Use dark theme").count() == 1
                for width, height in ((1440, 980), (390, 844)):
                    page.set_viewport_size({"width": width, "height": height})
                    widths = page.evaluate("({viewport: innerWidth, document: document.documentElement.scrollWidth})")
                    assert widths["document"] <= widths["viewport"], f"light theme overflow: {widths}"
                    page.screenshot(path=output / f"workbench-light-{width}.png", full_page=True)
                page.get_by_role("button", name="Use dark theme").click()
                page.wait_for_timeout(250)
                assert page.locator("html").get_attribute("data-theme") == "dark"
                assert not errors, "browser page errors: " + "; ".join(errors)
                print("E2E PASS: create, inspect, replay, compare, policy export, inert rendering, keyboard focus, dark/light theme, and 1440/1024/390 responsive checks")
                browser.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)


if __name__ == "__main__":
    main()
