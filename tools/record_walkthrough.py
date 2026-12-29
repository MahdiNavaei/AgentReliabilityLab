from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright
from agent_reliability_lab.workbench import make_server
import threading


def main() -> None:
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    video_dir = out / "video-source"
    video_dir.mkdir()
    server = make_server(out / "cases", port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    started = time.monotonic()
    checks = []
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            context = browser.new_context(
                viewport={"width": 1440, "height": 900},
                device_scale_factor=1,
                record_video_dir=str(video_dir),
                record_video_size={"width": 1440, "height": 900},
            )
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"http://127.0.0.1:{server.server_port}", wait_until="networkidle")
            assert "Karnamag" in page.title()
            page.wait_for_timeout(1800)
            page.get_by_role("button", name="Create sample case").click()
            page.locator("#case-workspace:not([hidden])").wait_for()
            page.wait_for_timeout(5200)
            checks.append("created synthetic sample case")

            page.get_by_role("button", name="Step 1, model, chat.completions").click()
            detail = page.locator("#event-data")
            for _ in range(60):
                if detail.is_visible() and detail.inner_text().strip():
                    break
                page.wait_for_timeout(100)
            assert detail.is_visible() and detail.inner_text().strip()
            page.wait_for_timeout(5200)
            checks.append("inspected recorded model request and response")

            page.get_by_role("button", name="Run recorded replay").click()
            page.locator("#replay-result").wait_for()
            replay_text = page.locator("#replay-result").inner_text()
            assert "Network used: no" in replay_text and "shipped" in replay_text
            # Show the actual result in the recording rather than leaving it below the fold.
            replay_result = page.locator("#replay-result")
            replay_result.evaluate("(element) => element.scrollIntoView({block: 'center', behavior: 'instant'})")
            page.wait_for_timeout(700)
            network_label = replay_result.get_by_text("Network used: no", exact=True)
            response = replay_result.locator("pre")
            # Assert the meaningful content is in view; allow fractional layout rounding.
            from playwright.sync_api import expect
            expect(network_label).to_be_in_viewport(ratio=0.95)
            expect(response).to_be_in_viewport(ratio=0.9)
            print("replay visible", network_label.bounding_box(), response.bounding_box())
            page.wait_for_timeout(5200)
            checks.append("ran recorded-only replay; visible network used: no and synthetic shipped result")

            page.get_by_role("button", name="Create comparison sample").click()
            baseline = page.locator("#baseline-case").input_value()
            field = page.locator("#candidate-case")
            for _ in range(60):
                candidate = field.input_value()
                if candidate and candidate != baseline:
                    break
                page.wait_for_timeout(100)
            assert candidate and candidate != baseline
            page.wait_for_timeout(5200)
            page.get_by_role("tab", name="Compare").click()
            page.get_by_role("button", name="Compare cases").click()
            page.locator("#diff-result").wait_for()
            diff_text = page.locator("#diff-result").inner_text()
            assert "First divergence at step 2" in diff_text
            page.wait_for_timeout(5200)
            checks.append("compared synthetic cases; visible first divergence at step 2")

            page.get_by_role("tab", name="Policy").click()
            page.get_by_role("button", name="Evaluate observed trace").click()
            page.locator("#policy-result").wait_for()
            policy_text = page.locator("#policy-result").inner_text()
            assert policy_text.startswith("PASS")
            page.wait_for_timeout(5200)
            with page.expect_download() as info:
                page.get_by_role("button", name="Download JSON report").click()
            info.value.save_as(out / "policy-report.json")
            report = json.loads((out / "policy-report.json").read_text())
            assert report["status"] == "PASS"
            page.wait_for_timeout(5200)
            checks.append("ran starter policy and exported the actual passing JSON report")

            page.get_by_role("button", name="Use light theme").click()
            page.wait_for_timeout(900)
            assert page.locator("html").get_attribute("data-theme") == "light"
            checks.append("showed light theme briefly")

            remaining = 48.0 - (time.monotonic() - started)
            if remaining > 0:
                page.wait_for_timeout(int(remaining * 1000))
            assert not errors, "; ".join(errors)
            video = page.video
            awaitable = None
            context.close()
            video.save_as(out / "karnamag-preview.webm")
            browser.close()
        duration = float(subprocess.check_output([
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(out / "karnamag-preview.webm")
        ], text=True).strip())
        digest = hashlib.sha256((out / "karnamag-preview.webm").read_bytes()).hexdigest()
        manifest = {
            "product": "Karnamag",
            "provenance": "actual local browser recording of synthetic-only UI",
            "source_commit": "dbb2645ddfabaa5c6eb011c706454f0c861cf429",
            "workflow_commit": os.environ.get("GITHUB_SHA"),
            "workflow_run_id": os.environ.get("GITHUB_RUN_ID"),
            "viewport": "1440x900",
            "duration_seconds": duration,
            "video": "karnamag-preview.webm",
            "video_sha256": digest,
            "checks": checks,
            "network_mode": "local loopback only; recorded replay reports network_used=false",
            "live_model_calls": 0,
        }
        (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
        print(json.dumps(manifest, indent=2))
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


if __name__ == "__main__":
    main()
