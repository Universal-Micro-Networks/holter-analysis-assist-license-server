#!/usr/bin/env python3
"""ローカル Docker（docker compose）上のライセンスサーバー UAT ランナー。

docs/uat-試験項目書.md の項目のうち、Cloudflare Access・HTTPS を要しないものを実施する。
管理画面は Playwright（Chromium）で操作する。ライセンスキーと管理トークンは
標準出力にも結果ファイルにも出さない。

前提: `docker compose up -d app` で http://127.0.0.1:8787 が応答する。
実行: holter-analysis-assist の .venv-integration の Python で
      python scripts/uat_docker.py
"""

from __future__ import annotations

import json
import re
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output" / "uat"
BASE = "http://127.0.0.1:8787"
JST = timezone(timedelta(hours=9))
KEY_RE = re.compile(r"lk_[0-9a-fA-F]{32}")
TODAY = datetime.now(JST).strftime("%Y%m%d-%H%M%S")
UA = "license-uat/1.0"


def redact(text: str) -> str:
    return KEY_RE.sub("lk_<redacted>", text)


def admin_token() -> str:
    for line in (ROOT / ".dev.vars").read_text(encoding="utf-8").splitlines():
        if line.startswith("ADMIN_API_TOKEN="):
            return line.split("=", 1)[1].strip()
    raise RuntimeError("ADMIN_API_TOKEN missing")


class Rate:
    """Stay under the 120 requests / 60 s limit except where a test needs to exceed it."""

    def __init__(self, per_minute: int = 100) -> None:
        self.per_minute = per_minute
        self.times: list[float] = []

    def wait(self) -> None:
        now = time.time()
        self.times = [t for t in self.times if now - t < 60]
        if len(self.times) >= self.per_minute:
            time.sleep(60 - (now - self.times[0]) + 0.5)
            now = time.time()
            self.times = [t for t in self.times if now - t < 60]
        self.times.append(time.time())


RATE = Rate()


def call(
    method: str,
    path: str,
    *,
    token: str | None = None,
    body: dict[str, Any] | None = None,
    pace: bool = True,
) -> tuple[int, Any, dict[str, str]]:
    if pace:
        RATE.wait()
    data = None if body is None else json.dumps(body).encode("utf-8")
    headers = {"User-Agent": UA, "Accept": "application/json"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(BASE + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            status, raw, hdrs = resp.status, resp.read(), dict(resp.headers.items())
    except urllib.error.HTTPError as err:
        status, raw, hdrs = err.code, err.read(), dict(err.headers.items())
    text = raw.decode("utf-8", errors="replace")
    try:
        parsed: Any = json.loads(text) if text else None
    except json.JSONDecodeError:
        parsed = text
    return status, parsed, hdrs


def code_of(body: Any) -> str | None:
    if isinstance(body, dict) and isinstance(body.get("error"), dict):
        return body["error"].get("code")
    return None


def message_of(body: Any) -> str:
    if isinstance(body, dict) and isinstance(body.get("error"), dict):
        return str(body["error"].get("message", ""))
    return ""


class Suite:
    def __init__(self) -> None:
        self.rows: list[dict[str, str]] = []

    def record(self, case: str, result: str, evidence: str, note: str = "") -> None:
        evidence = redact(evidence)
        note = redact(note)
        self.rows.append({"id": case, "result": result, "evidence": evidence, "note": note})
        mark = {"合格": "PASS", "不合格": "FAIL"}.get(result, "SKIP")
        print(f"{mark} {case} {evidence}", flush=True)

    def check(self, case: str, ok: bool, evidence: str, note: str = "") -> None:
        self.record(case, "合格" if ok else "不合格", evidence, note)

    def skip(self, case: str, reason: str) -> None:
        self.record(case, "未実施", reason)


def admin(path: str, payload: dict[str, Any], token: str | None = None) -> tuple[int, Any]:
    status, body, _ = call("POST", f"/v1/admin/{path}", token=token or admin_token(), body=payload)
    return status, body


def issue(limit: int) -> str:
    status, body = admin("licenses", {"monthly_limit": limit})
    if status != 201:
        raise RuntimeError(f"issue failed HTTP {status}")
    return body["data"]["license_key"]


def usage(key: str, pace: bool = True) -> tuple[int, Any]:
    status, body, _ = call("POST", "/v1/usage", token=key, pace=pace)
    return status, body


def current(key: str) -> dict[str, Any]:
    status, body, _ = call("GET", "/v1/usage/current", token=key)
    if status != 200:
        raise RuntimeError(f"current failed HTTP {status}")
    return body["data"]


def verify(key: str) -> tuple[int, Any]:
    status, body, _ = call("POST", "/v1/licenses/verify", token=key)
    return status, body


INTERNAL_MARKERS = ("Traceback", "SELECT ", "INSERT ", ".py", "sqlite", "D1_", "File \"")


def no_internal(body: Any) -> bool:
    text = body if isinstance(body, str) else json.dumps(body, ensure_ascii=False)
    return not any(marker.lower() in text.lower() for marker in INTERNAL_MARKERS)


def run_api(suite: Suite, issued: list[str]) -> dict[str, str]:
    # ENV
    status, body, _ = call("GET", "/healthz")
    suite.check("UAT-ENV-01", status == 200 and body == {"ok": True, "data": {"status": "ok"}}, f"HTTP {status} {json.dumps(body)}")
    suite.check("P-01", status == 200 and body == {"ok": True, "data": {"status": "ok"}}, f"HTTP {status}")
    status, body, _ = call("POST", "/v1/admin/licenses", body={"monthly_limit": 1})
    suite.check("UAT-ENV-02", status == 401 and body.get("ok") is False and code_of(body) == "unauthorized", f"HTTP {status} code={code_of(body)}")
    suite.check("P-02", status == 401, f"HTTP {status}")
    env02_body = body

    # ADM-01
    status, body, _ = call("POST", "/v1/admin/licenses", token=admin_token(), body={"monthly_limit": 2})
    lim_key = body["data"]["license_key"] if status == 201 else ""
    issued.append(lim_key)
    g_status, g_body = admin("licenses/get", {"license_key": lim_key})
    suite.check(
        "UAT-ADM-01",
        status == 201 and KEY_RE.fullmatch(lim_key) is not None and body["data"]["monthly_limit"] == 2
        and body["data"]["status"] == "active" and g_status == 200
        and g_body["data"]["monthly_limit"] == 2 and g_body["data"]["status"] == "active",
        f"issue HTTP {status} limit=2 status=active; get HTTP {g_status}",
    )

    # Client API with the limit-2 key is used later; first a fresh unlimited key for API-01/04/08
    key = issue(0)
    issued.append(key)
    status, body = verify(key)
    data = body.get("data", {}) if isinstance(body, dict) else {}
    suite.check("UAT-ENV-03", status == 200 and isinstance(body, dict) and body.get("ok") is True, f"JSON HTTP {status}, Access への誘導なし")
    suite.check("P-05", status == 200, f"HTTP {status}")
    suite.check(
        "UAT-API-01",
        status == 200 and data.get("valid") is True and data.get("status") == "active" and data.get("monthly_limit") == 0,
        f"HTTP {status} valid={data.get('valid')} status={data.get('status')} monthly_limit={data.get('monthly_limit')}",
    )

    unknown = "lk_" + "0" * 32
    results = [verify(unknown), usage(unknown), call("GET", "/v1/usage/current", token=unknown)[:2]]
    api02_ok = all(
        s in (401, 403, 404) and code_of(b) == "license_invalid" and message_of(b) == "The license key is not valid."
        for s, b in results
    )
    suite.check("UAT-API-02", api02_ok, "verify/usage/current HTTP " + ",".join(str(s) for s, _ in results) + " code=license_invalid")
    api02_body = results[0][1]

    s1, b1, _ = call("POST", "/v1/licenses/verify")
    s2, b2, _ = call("POST", "/v1/licenses/verify", token="invalid")
    suite.check("UAT-API-03", code_of(b1) == "invalid_request" and code_of(b2) == "invalid_request", f"no header HTTP {s1}, Bearer invalid HTTP {s2}, code=invalid_request")
    api03_body = b1

    before = current(key)
    s, b = usage(key)
    after = current(key)
    suite.check(
        "UAT-API-04",
        s == 201 and b["data"].get("allowed") is True and after["used"] == before["used"] + 1
        and after["period"]["timezone"] == "Asia/Tokyo" and after["remaining"] is None,
        f"usage HTTP {s} allowed={b['data'].get('allowed')} used {before['used']}->{after['used']} tz={after['period']['timezone']} remaining=null",
    )
    u1 = current(key)["used"]
    current(key)
    current(key)
    u2 = current(key)["used"]
    suite.check("UAT-API-08", u1 == u2, f"used {u1}->{u2} after two inquiries")

    # ADM-02 / 03
    r1 = usage(lim_key)
    r2 = usage(lim_key)
    r3 = usage(lim_key)
    cur = current(lim_key)
    logs_status, logs = admin("usage/logs", {"license_key": lim_key, "from": "2026-01-01T00:00:00+09:00", "to": "2027-01-01T00:00:00+09:00"})
    log_count = len(logs["data"]["entries"]) if logs_status == 200 else -1
    suite.check(
        "UAT-ADM-02",
        r1[0] == 201 and r2[0] == 201 and code_of(r3[1]) == "monthly_limit_reached" and cur["used"] == 2 and cur["remaining"] == 0 and log_count == 2,
        f"usage {r1[0]},{r2[0]},{r3[0]} code={code_of(r3[1])} used={cur['used']} remaining={cur['remaining']} logs={log_count}",
    )
    up_status, up_body = admin("licenses/update-limit", {"license_key": lim_key, "monthly_limit": 3})
    r4 = usage(lim_key)
    r5 = usage(lim_key)
    suite.check(
        "UAT-ADM-03",
        up_status == 200 and up_body["data"]["monthly_limit"] == 3 and r4[0] == 201 and code_of(r5[1]) == "monthly_limit_reached",
        f"update HTTP {up_status} -> usage {r4[0]},{r5[0]} code={code_of(r5[1])}",
    )

    # ADM-04
    bad_values: list[Any] = [-1, 1.5, 1000001]
    issue_codes = []
    for value in bad_values:
        s, b, _ = call("POST", "/v1/admin/licenses", token=admin_token(), body={"monthly_limit": value})
        issue_codes.append((s, code_of(b)))
        if s == 201:
            issued.append(b["data"]["license_key"])
    update_codes = []
    for value in bad_values:
        s, b = admin("licenses/update-limit", {"license_key": lim_key, "monthly_limit": value})
        update_codes.append((s, code_of(b)))
    _, after_get = admin("licenses/get", {"license_key": lim_key})
    zero_status, zero_body, _ = call("POST", "/v1/admin/licenses", token=admin_token(), body={"monthly_limit": 0})
    if zero_status == 201:
        issued.append(zero_body["data"]["license_key"])
    suite.check(
        "UAT-ADM-04",
        all(c == "invalid_request" for _, c in issue_codes + update_codes) and after_get["data"]["monthly_limit"] == 3 and zero_status == 201,
        f"issue {issue_codes} update {update_codes}; limit stays {after_get['data']['monthly_limit']}; limit 0 issue HTTP {zero_status}",
    )

    # ADM-07 on a separate key
    key7 = issue(0)
    issued.append(key7)
    s_sus, _ = admin("licenses/suspend", {"license_key": key7})
    v_sus = verify(key7)
    s_act, _ = admin("licenses/activate", {"license_key": key7})
    v_act = verify(key7)
    suite.check(
        "UAT-ADM-07",
        s_sus == 200 and code_of(v_sus[1]) == "license_suspended" and s_act == 200 and v_act[0] == 200,
        f"suspend HTTP {s_sus} verify={code_of(v_sus[1])}; activate HTTP {s_act} verify HTTP {v_act[0]}",
    )

    # ADM-08
    wrong = []
    for path, payload in (("licenses", {"monthly_limit": 1}), ("licenses/get", {"license_key": key7}), ("licenses/suspend", {"license_key": key7})):
        s, b, _ = call("POST", f"/v1/admin/{path}", token="wrong-token", body=payload)
        wrong.append((s, code_of(b)))
        if s == 201:
            issued.append(b["data"]["license_key"])
    _, still = admin("licenses/get", {"license_key": key7})
    suite.check("UAT-ADM-08", all(c == "unauthorized" for _, c in wrong) and still["data"]["status"] == "active", f"{wrong}; target stays active")

    # ADM-05 / 06
    s_sus, _ = admin("licenses/suspend", {"license_key": lim_key})
    logs_status, logs = admin("usage/logs", {"license_key": lim_key, "from": "2026-01-01T00:00:00+09:00", "to": "2027-01-01T00:00:00+09:00"})
    kept = len(logs["data"]["entries"]) if logs_status == 200 else -1
    admin("licenses/activate", {"license_key": lim_key})
    suite.check("UAT-ADM-05", s_sus == 200 and kept == 3, f"after suspend logs={kept} (3 recorded)")
    month = datetime.now(JST).strftime("%Y-%m")
    m_status, m_body = admin("usage/monthly", {"license_key": lim_key, "month": month})
    suite.check(
        "UAT-ADM-06",
        logs_status == 200 and all("used_at" in e for e in logs["data"]["entries"]) and m_status == 200 and m_body["data"]["used"] == 3,
        f"logs HTTP {logs_status} entries={kept}; monthly {month} used={m_body['data']['used'] if m_status == 200 else None}",
    )

    return {
        "lim_key": lim_key,
        "api_key": key,
        "env02": json.dumps(env02_body, ensure_ascii=False),
        "api02": json.dumps(api02_body, ensure_ascii=False),
        "api03": json.dumps(api03_body, ensure_ascii=False),
    }


def run_limits(suite: Suite, issued: list[str]) -> None:
    key = issue(10)
    issued.append(key)
    RATE.wait()
    time.sleep(61)  # concurrency test sends 30 requests at once; start from an empty window

    def one(_: int) -> tuple[int, str | None]:
        status, body, _ = call("POST", "/v1/usage", token=key, pace=False)
        return status, code_of(body)

    with ThreadPoolExecutor(max_workers=30) as pool:
        outcomes = list(pool.map(one, range(30)))
    ok = sum(1 for s, _ in outcomes if s == 201)
    refused = sum(1 for _, c in outcomes if c == "monthly_limit_reached")
    other = [s for s, c in outcomes if s != 201 and c != "monthly_limit_reached"]
    time.sleep(61)
    used = current(key)["used"]
    _, logs = admin("usage/logs", {"license_key": key, "from": "2026-01-01T00:00:00+09:00", "to": "2027-01-01T00:00:00+09:00"})
    count = len(logs["data"]["entries"])
    suite.check("UAT-LIM-01", ok == 10 and used == 10 and count == 10, f"201={ok} monthly_limit_reached={refused} other={other} used={used} logs={count}")
    suite.skip("UAT-LIM-02", "実施日が月初ではなく、前月の利用記録があるライセンスを当日中に用意できない")


def console_checks(suite: Suite, ctx: dict[str, str], issued: list[str]) -> None:
    from playwright.sync_api import sync_playwright

    name = f"UAT-{TODAY}-01"
    urls: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(permissions=["clipboard-read", "clipboard-write"])
        page = context.new_page()
        dialogs: list[str] = []
        page.on("dialog", lambda d: (dialogs.append(d.message), d.dismiss()))

        def track() -> None:
            urls.append(page.url)

        def goto(url: str) -> None:
            for _ in range(3):
                response = page.goto(url)
                if response is None or response.status != 429:
                    return
                time.sleep(61)
            raise RuntimeError("console stayed rate limited")

        def open_menu() -> None:
            if not page.locator("#console-menu").is_visible():
                page.click("button[aria-controls='console-menu']")
                page.wait_for_selector("#console-menu.show", timeout=5000)

        def list_total() -> int:
            text = page.locator("nav[aria-label='ページ'] span").first.inner_text()
            m = re.search(r"全 ([\d,]+) 件中", text)
            return int(m.group(1).replace(",", "")) if m else -1

        def search(q: str) -> None:
            goto(f"{BASE}/console/licenses")
            page.fill("#q", q)
            page.press("#q", "Enter")
            page.wait_for_load_state("networkidle")
            track()

        # AUTH: local Docker has no Cloudflare Access
        resp = page.goto(f"{BASE}/console/licenses")
        local_open = resp is not None and resp.status == 200 and "ライセンス一覧" in page.content()
        for case in ("UAT-AUTH-01", "UAT-AUTH-02", "UAT-AUTH-03", "UAT-AUTH-04", "UAT-AUTH-06", "P-03", "P-04"):
            suite.skip(case, "ローカル Docker には Cloudflare Access がなく、開発用運営者で入るため確認できない")
        suite.skip("UAT-AUTH-05", "8 時間の放置が必要。画面セッションの無操作失効は自動テストで担保")
        suite.record("LOCAL-CONSOLE", "合格" if local_open else "不合格", f"127.0.0.1 で開発用運営者として一覧 HTTP {resp.status if resp else None}", "UAT 項目ではなくローカル予行の前提確認")

        # CON-01
        open_menu()
        page.click("text=新しいライセンスを発行する")
        page.wait_for_url("**/console/licenses/new")
        track()
        no_limit_field = page.locator("[name='monthly_limit']").count() == 0
        page.fill("#memo", name)
        page.click("button:has-text('発行する')")
        page.wait_for_url(re.compile(r"/console/licenses/lic_[0-9a-f]{16}$"))
        track()
        detail_url = page.url
        public_id = detail_url.rsplit("/", 1)[1]
        body = page.content()
        key_match = re.search(r'id="license-key"[^>]*>(lk_[0-9a-f]{32})<', body)
        con_key = key_match.group(1) if key_match else ""
        issued.append(con_key)
        suite.check(
            "UAT-CON-01",
            "ライセンスを発行しました。" in body and bool(con_key) and name in body and "有効" in body and no_limit_field
            and "上限" not in page.locator("dl").inner_text(),
            f"公開 ID {public_id}、ライセンシー {name}、状態 有効、発行フォームに上限欄なし",
        )

        # CON-02
        shown = page.locator("#license-key").inner_text().strip()
        page.click("[data-copy-target='license-key']")
        page.wait_for_function("() => document.querySelector('[data-copy-target]').textContent.includes('コピー')")
        pasted = page.evaluate("() => navigator.clipboard.readText()")
        suite.check("UAT-CON-02", pasted == shown and bool(shown), "コピーした値が画面のキーと一致（値は記録しない）")

        # CON-10
        dl = page.locator("dl").inner_text()
        suite.check(
            "UAT-CON-10",
            all(label in dl for label in ("ライセンスキー", "ライセンシー", "状態", "発行日時", "最終更新日時"))
            and "利用回数" in body and "上限" not in dl and "残り" not in body
            and "ライセンス一覧" in page.locator("nav[aria-label='パンくずリスト']").inner_text()
            and re.search(r"/console/licenses/lic_[0-9a-f]{16}$", page.url) is not None and "lk_" not in page.url,
            f"詳細の表示項目を確認。URL は /console/licenses/{public_id}",
        )

        # CON-04
        goto(f"{BASE}/console/licenses")
        track()
        headers = [h.strip() for h in page.locator("thead th").all_inner_texts()]
        rows = page.locator("tbody tr")
        first_row = rows.first.inner_text() if rows.count() else ""
        dates = [rows.nth(i).locator("td").nth(3).inner_text().strip() for i in range(rows.count())]
        suite.check(
            "UAT-CON-04",
            [h.rstrip("↕▲▼ ") for h in headers][:2] == ["ライセンシー", "状態"] and any("当月の利用回数" in h for h in headers)
            and any("発行日時" in h for h in headers) and not any("上限" in h for h in headers)
            and name in first_row and "有効" in first_row and dates == sorted(dates, reverse=True)
            and all(re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", d) for d in dates),
            f"列={headers}。先頭行が {name}、発行日時は新しい順",
        )

        # CON-05
        search(name)
        found = page.locator("tbody tr").count()
        url_after = page.url
        search("")
        cleared = list_total()
        fragment = con_key[:8]
        search(fragment)
        by_key = page.locator("tbody tr").count()
        key_in_url = any("lk_" in u or fragment in u or name in u for u in urls)
        search(name)
        name_rows = [page.locator("tbody tr").nth(i).inner_text() for i in range(page.locator("tbody tr").count())]
        suite.check(
            "UAT-CON-05",
            found >= 1 and all(name in row for row in name_rows) and cleared > 1 and by_key >= 1 and not key_in_url
            and "q=" not in url_after and page.locator("form[role=search] button").count() == 0,
            f"ライセンシー検索 {found} 件はすべて {name} を含む、空欄で全 {cleared} 件、キー一部で {by_key} 件。URL に検索語・キーなし",
        )

        # CON-07
        search("UAT-該当なし-xyz")
        suite.check("UAT-CON-07", "該当するライセンスはありません。" in page.content(), "該当なしの文言を表示")

        # API-04 etc. already recorded usage on ctx key; record usage on console key for CON-15/16
        before = current(con_key)["used"]
        u_status, _ = usage(con_key)
        after = current(con_key)
        goto(detail_url)
        track()
        shown_used = page.locator(".stat-value").inner_text()
        month_value = page.input_value("#month")
        this_month = datetime.now(JST).strftime("%Y-%m")
        prev_month = (datetime.now(JST).replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
        page.fill("#month", prev_month)
        page.click("button:has-text('表示')")
        page.wait_for_load_state("networkidle")
        prev_used = page.locator(".stat-value").inner_text()
        suite.check(
            "UAT-CON-15",
            u_status == 201 and after["used"] == before + 1 and shown_used.startswith(str(after["used"])) and month_value == this_month
            and prev_used.startswith("0") and page.input_value("#month") == prev_month,
            f"当月 {month_value} の表示 {shown_used}（API used={after['used']}）、{prev_month} は {prev_used}",
        )

        # CON-16
        goto(detail_url)
        page.click("text=利用履歴を見る")
        page.wait_for_load_state("networkidle")
        track()
        default_rows = page.locator("tbody tr td").all_inner_texts()
        today = datetime.now(JST).strftime("%Y-%m-%d")
        page.fill("#from", today)
        page.fill("#to", today)
        page.click("button:has-text('表示')")
        page.wait_for_load_state("networkidle")
        day_rows = page.locator("tbody tr td").all_inner_texts()
        page.fill("#from", "2020-01-01")
        page.fill("#to", "2020-01-02")
        page.click("button:has-text('表示')")
        page.wait_for_load_state("networkidle")
        empty_text = page.content()
        suite.check(
            "UAT-CON-16",
            len(default_rows) == after["used"] and default_rows == sorted(default_rows) and all(r.startswith(today) for r in day_rows)
            and len(day_rows) == after["used"] and "この期間の利用はありません。" in empty_text
            and all(re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", r.strip()) for r in default_rows),
            f"期間未指定 {len(default_rows)} 件（古い順、当日 {today}）、当日指定 {len(day_rows)} 件、記録のない期間は「利用はありません」",
        )

        # CON-17
        page.fill("#from", today)
        page.fill("#to", (datetime.now(JST) - timedelta(days=1)).strftime("%Y-%m-%d"))
        page.click("button:has-text('表示')")
        page.wait_for_load_state("networkidle")
        bad = page.content()
        suite.check(
            "UAT-CON-17",
            "開始日は終了日以前の日付を指定してください。" in bad and "期間の指定に誤りがあるため、履歴を表示していません。" in bad
            and page.locator("tbody tr").count() == 0,
            "逆順の期間で両方の文言が出て、履歴は表示されない",
        )

        # CON-12 / API-06 / CON-13 / API-07 / API-05
        goto(detail_url)
        page.click("button:has-text('停止する')")
        page.wait_for_load_state("networkidle")
        confirm_text = page.content()
        asked = "よろしいですか" in confirm_text and verify(con_key)[0] == 200
        page.click("a:has-text('キャンセル')")
        page.wait_for_load_state("networkidle")
        still_active = "有効" in page.locator("dl").inner_text()
        page.click("button:has-text('停止する')")
        page.wait_for_load_state("networkidle")
        page.click("form button:has-text('停止する')")
        page.wait_for_load_state("networkidle")
        track()
        suspended_page = page.content()
        suite.check(
            "UAT-CON-12",
            asked and still_active and "ライセンスを停止しました。" in suspended_page and "停止中" in page.locator("dl").inner_text(),
            "確認画面で停止前は有効のまま、キャンセルで有効維持、確認後に停止中",
        )
        used_before = None
        try:
            used_before = current(con_key)
        except RuntimeError:
            pass
        suspended_calls = [verify(con_key), usage(con_key), call("GET", "/v1/usage/current", token=con_key)[:2]]
        goto(detail_url)
        page.fill("#month", this_month)
        page.click("button:has-text('表示')")
        page.wait_for_load_state("networkidle")
        used_after_text = page.locator(".stat-value").inner_text()
        suite.check(
            "UAT-API-06",
            all(code_of(b) == "license_suspended" for _, b in suspended_calls) and used_after_text.startswith(str(after["used"])),
            "停止中の verify/usage/current は license_suspended。画面の当月回数は " + used_after_text,
        )

        # CON-06 while suspended
        goto(f"{BASE}/console/licenses")
        page.fill("#q", "")
        page.select_option("#status", "suspended")
        page.wait_for_load_state("networkidle")
        sus_states = [page.locator("tbody tr").nth(i).locator("td").nth(1).inner_text() for i in range(page.locator("tbody tr").count())]
        goto(f"{BASE}/console/licenses")
        page.fill("#q", "UAT-")
        page.select_option("#status", "active")
        page.wait_for_load_state("networkidle")
        act_rows = [page.locator("tbody tr").nth(i).inner_text() for i in range(page.locator("tbody tr").count())]
        suite.check(
            "UAT-CON-06",
            bool(sus_states) and all("停止中" in s for s in sus_states) and bool(act_rows)
            and all("有効" in r and "UAT-" in r for r in act_rows),
            f"停止中 {len(sus_states)} 件はすべて停止中。検索語 UAT- と有効の組合せ {len(act_rows)} 件",
        )

        goto(detail_url)
        page.click("button:has-text('再開する')")
        page.wait_for_load_state("networkidle")
        asked = "よろしいですか" in page.content()
        page.click("a:has-text('キャンセル')")
        page.wait_for_load_state("networkidle")
        still_suspended = "停止中" in page.locator("dl").inner_text()
        page.click("button:has-text('再開する')")
        page.wait_for_load_state("networkidle")
        page.click("form button:has-text('再開する')")
        page.wait_for_load_state("networkidle")
        suite.check(
            "UAT-CON-13",
            asked and still_suspended and "ライセンスを再開しました。" in page.content() and "有効" in page.locator("dl").inner_text(),
            "確認なしでは再開せず、キャンセルで停止中維持、確認後に有効",
        )
        v = verify(con_key)
        u = usage(con_key)
        suite.check("UAT-API-07", v[0] == 200 and u[0] == 201, f"verify HTTP {v[0]} usage HTTP {u[0]}")
        v = verify(con_key)
        more = [usage(con_key)[0], usage(con_key)[0]]
        cur = current(con_key)
        suite.check(
            "UAT-API-05",
            v[1]["data"]["monthly_limit"] == 0 and more == [201, 201] and cur["remaining"] is None,
            f"monthly_limit=0、追加 usage {more}、remaining=null、used={cur['used']}",
        )

        # CON-11
        goto(detail_url)
        updated_before = page.locator("dl").inner_text()
        time.sleep(1.1)
        page.fill("#new_memo", f"{name}-改")
        page.click("button:has-text('ライセンシーを保存する')")
        page.wait_for_load_state("networkidle")
        dl = page.locator("dl").inner_text()
        suite.check("UAT-CON-11", "ライセンシーを変更しました。" in page.content() and f"{name}-改" in dl, f"ライセンシーを {name}-改 に変更")

        # CON-19
        audit = page.locator("section", has=page.locator("text=操作の記録")).inner_text()
        actions = page.locator("section:has-text('操作の記録') tbody tr td:nth-child(3)").all_inner_texts()
        audit_html = page.locator("section:has-text('操作の記録')").inner_html()
        suite.check(
            "UAT-CON-19",
            actions[:4] == ["ライセンシーの変更", "再開", "停止", "発行"] and "dev-operator@example.com" in audit
            and f"{name}-改" in audit and "lk_" not in audit_html and "削除" not in audit and "編集" not in audit,
            f"操作順（新しい順）={actions[:4]}、運営者メールあり、変更前後あり、キーなし",
        )

        # CON-08
        search("")
        goto(f"{BASE}/console/licenses?sort=created_at&order=asc")
        asc = [page.locator("tbody tr").nth(i).locator("td").nth(3).inner_text() for i in range(page.locator("tbody tr").count())]
        page.click("a.sort-link:has-text('発行日時')")
        page.wait_for_load_state("networkidle")
        desc = [page.locator("tbody tr").nth(i).locator("td").nth(3).inner_text() for i in range(page.locator("tbody tr").count())]
        page.click("a.sort-link:has-text('当月の利用回数')")
        page.wait_for_load_state("networkidle")
        used_order_url = page.url
        used_vals = [int(page.locator("tbody tr").nth(i).locator("td").nth(2).inner_text().replace(",", "")) for i in range(page.locator("tbody tr").count())]
        used_sorted = used_vals == sorted(used_vals) or used_vals == sorted(used_vals, reverse=True)
        if page.locator("a.page-link:has-text('次へ')").count():
            page.click("a.page-link:has-text('次へ')")
            page.wait_for_load_state("networkidle")
            kept = "sort=used" in page.url
        else:
            page.reload()
            kept = "sort=used" in page.url
        suite.check(
            "UAT-CON-08",
            asc == sorted(asc) and desc == sorted(desc, reverse=True) and used_sorted and "sort=used" in used_order_url and kept,
            f"発行日時 昇順 {len(asc)} 件・降順 {len(desc)} 件、利用回数で整列、移動後も sort=used を保持",
        )

        # CON-14
        texts = []
        for url in (f"{BASE}/console/licenses", detail_url, f"{detail_url}/usage"):
            goto(url)
            texts.append(page.content())
        suite.check("UAT-CON-14", not any(re.search(r">\s*(削除|Delete)", t) for t in texts), "一覧・詳細・利用履歴に削除の操作なし")

        # CON-20
        goto(detail_url)
        form = page.locator("form[action$='/memo']")
        csrf = form.locator("[name=csrf_token]").input_value()
        req_id = form.locator("[name=request_id]").input_value()
        page.fill("#new_memo", f"{name}-再送")
        page.click("button:has-text('ライセンシーを保存する')")
        page.wait_for_load_state("networkidle")
        replay = context.request.post(
            f"{detail_url}/memo",
            form={"csrf_token": csrf, "request_id": req_id, "memo": f"{name}-再送2"},
            headers={"Origin": BASE, "Referer": detail_url},
        )
        goto(detail_url)
        memo_changes = page.locator("section:has-text('操作の記録') tbody tr td:nth-child(3)").all_inner_texts().count("ライセンシーの変更")
        suite.check(
            "UAT-CON-20",
            "この操作はすでに実行されています。" in replay.text() and f"{name}-再送2" not in page.locator("dl").inner_text() and memo_changes == 2,
            f"同じ request_id の再送 HTTP {replay.status}、ライセンシーは変わらず、変更の記録は {memo_changes} 件",
        )

        # CON-21
        resp = page.goto(f"{BASE}/console/licenses/lic_0000000000000000")
        missing = page.content()
        suite.check("UAT-CON-21", "ライセンスが見つかりません。" in missing and no_internal(missing), f"HTTP {resp.status if resp else None}、見つからない旨を表示、内部情報なし")

        # CON-22
        xss = "<script>alert(1)</script>"
        goto(detail_url)
        page.fill("#new_memo", xss)
        page.click("button:has-text('ライセンシーを保存する')")
        page.wait_for_load_state("networkidle")
        shown_xss = xss in page.locator("dl").inner_text()
        injected = page.locator("dl script").count()
        search(xss)
        listed = xss in page.locator("tbody").inner_text() if page.locator("tbody").count() else False
        goto(detail_url)
        page.fill("#new_memo", f"{name}-改")
        page.click("button:has-text('ライセンシーを保存する')")
        page.wait_for_load_state("networkidle")
        suite.check("UAT-CON-22", shown_xss and injected == 0 and listed and not dialogs, "入力文字がそのまま表示、script 要素なし、ダイアログなし。確認後に名前を戻した")

        # CON-03
        goto(f"{BASE}/console/licenses/new")
        page.evaluate("() => document.getElementById('memo').removeAttribute('maxlength')")
        page.fill("#memo", "U" * 201)
        page.click("button:has-text('発行する')")
        page.wait_for_load_state("networkidle")
        rejected = page.content()
        suite.check(
            "UAT-CON-03",
            "ライセンシーは 200 文字以内で入力してください。" in rejected and "ライセンスを発行しました。" not in rejected,
            "201 文字で入力誤りの文言が出て、発行されない",
        )

        # CON-09 and CON-18 need volume; done via API then viewed in the browser
        search("")
        total = list_total()
        extra: list[str] = []
        while total < 21:
            extra.append(issue(0))
            total += 1
        issued.extend(extra)
        goto(f"{BASE}/console/licenses")
        first_count = page.locator("tbody tr").count()
        summary = page.locator("nav[aria-label='ページ'] span").first.inner_text()
        page.click("a.page-link:has-text('次へ')")
        page.wait_for_load_state("networkidle")
        next_ok = "page=2" in page.url and page.locator("tbody tr").count() >= 1
        page.click("a.page-link:has-text('前へ')")
        page.wait_for_load_state("networkidle")
        page.click("a.page-link:text-is('2')")
        page.wait_for_load_state("networkidle")
        page2_ok = "page=2" in page.url
        page.click("a.page-link:has-text('前へ')")
        page.wait_for_load_state("networkidle")
        suite.check(
            "UAT-CON-09",
            first_count == 20 and "1〜20 件" in summary and next_ok and page2_ok and "page=2" not in page.url,
            f"{summary}、1 ページ {first_count} 件、次へ・ページ番号・前へで移動",
        )

        bulk = issue(0)
        issued.append(bulk)
        recorded = 0
        while recorded < 101:
            s, body = usage(bulk)
            if s == 201:
                recorded += 1
            elif s == 429 or code_of(body) == "rate_limited":
                time.sleep(61)
            else:
                break
        _, bulk_info = admin("licenses/get", {"license_key": bulk})
        # find public id through the list is not possible without memo; set memo through console after locating via search is impossible.
        # The console detail URL needs the public id; look it up by opening the newest row after setting nothing.
        goto(f"{BASE}/console/licenses?sort=created_at&order=desc")
        bulk_id = ""
        for i in range(page.locator("tbody tr").count()):
            href = page.locator("tbody tr").nth(i).locator("a").get_attribute("href") or ""
            goto(BASE + href)
            if page.locator("#license-key").inner_text().strip() == bulk:
                bulk_id = href.rsplit("/", 1)[1]
                break
            goto(f"{BASE}/console/licenses?sort=created_at&order=desc")
        goto(f"{BASE}/console/licenses/{bulk_id}/usage")
        first_page = page.locator("tbody tr").count()
        more = page.locator("a:has-text('続きを表示')")
        more_ok = False
        if more.count():
            more.click()
            page.wait_for_load_state("networkidle")
            more_ok = page.locator("tbody tr").count() >= 1
        suite.check(
            "UAT-CON-18",
            recorded == 101 and first_page == 100 and more_ok,
            f"公開 ID {bulk_id}、記録 {recorded} 件、最初のページ {first_page} 件、続きを表示={more_ok}",
        )

        # SEC-01 / 02
        suite.check("UAT-SEC-01", not any("lk_" in u or "q=" in u for u in urls) and "lk_" not in page.url, f"記録した画面 URL {len(urls)} 件にキー・検索語なし")
        resp = context.request.get(f"{BASE}/console/licenses")
        csp = resp.headers.get("content-security-policy", "")
        xfo = resp.headers.get("x-frame-options", "")
        suite.check("UAT-SEC-02", "frame-ancestors 'none'" in csp and xfo.upper() == "DENY", f"CSP frame-ancestors none、X-Frame-Options={xfo}")

        # SEC-04: POST without CSRF token
        goto(detail_url)
        forged = context.request.post(f"{detail_url}/suspend", form={"request_id": "forged", "confirmed": "1"})
        goto(detail_url)
        suite.check("UAT-SEC-04", "有効" in page.locator("dl").inner_text() and "画面を開き直してから操作してください" in forged.text(), f"CSRF トークンなしの停止 HTTP {forged.status}、状態は有効のまま")

        # INT-01
        int_name = f"UAT-{TODAY}-INT"
        goto(f"{BASE}/console/licenses/new")
        page.fill("#memo", int_name)
        page.click("button:has-text('発行する')")
        page.wait_for_url(re.compile(r"/console/licenses/lic_[0-9a-f]{16}$"))
        int_url = page.url
        int_key = page.locator("#license-key").inner_text().strip()
        issued.append(int_key)
        steps = [verify(int_key)[0] == 200, usage(int_key)[0] == 201]
        goto(int_url)
        steps.append(page.locator(".stat-value").inner_text().startswith("1"))
        page.click("button:has-text('停止する')")
        page.wait_for_load_state("networkidle")
        page.click("form button:has-text('停止する')")
        page.wait_for_load_state("networkidle")
        steps.append(code_of(usage(int_key)[1]) == "license_suspended")
        goto(int_url)
        page.click("button:has-text('再開する')")
        page.wait_for_load_state("networkidle")
        page.click("form button:has-text('再開する')")
        page.wait_for_load_state("networkidle")
        steps.append(usage(int_key)[0] == 201)
        actions = page.locator("section:has-text('操作の記録') tbody tr td:nth-child(3)").all_inner_texts()
        steps.append(all(a in actions for a in ("発行", "停止", "再開")))
        suite.check("UAT-INT-01", all(steps), f"公開 ID {int_url.rsplit('/', 1)[1]}、各段階の一致={steps}")

        browser.close()

    # SEC-06
    s_nf, b_nf, _ = call("GET", "/v1/does-not-exist")
    bodies = [ctx["env02"], ctx["api02"], ctx["api03"], missing, b_nf]
    suite.check("UAT-SEC-06", all(no_internal(b) for b in bodies) and code_of(b_nf) is not None, f"失敗応答 5 種に内部情報なし。未知パス HTTP {s_nf} code={code_of(b_nf)}")

    # INT-02
    key = ctx["api_key"]
    ok_bodies = [verify(key)[1], usage(key)[1], call("GET", "/v1/usage/current", token=key)[1]]
    shapes = all(isinstance(b, dict) and b.get("ok") is True and isinstance(b.get("data"), dict) for b in ok_bodies)
    fields = {"valid", "monthly_limit", "status"} <= set(ok_bodies[0]["data"]) and {"allowed", "used", "remaining", "period"} <= set(ok_bodies[1]["data"])
    fails = [verify("lk_" + "0" * 32)[1], usage(int_key)[1]]
    admin("licenses/suspend", {"license_key": int_key})
    fails[1] = usage(int_key)[1]
    lim = usage(ctx["lim_key"])[1]
    fail_ok = all(isinstance(b, dict) and b.get("ok") is False and code_of(b) and message_of(b) for b in fails + [lim])
    suite.check("UAT-INT-02", shapes and fields and fail_ok and code_of(lim) == "monthly_limit_reached", f"成功応答の形式一致、失敗 code={[code_of(b) for b in fails + [lim]]}")

    suite.skip("UAT-SEC-03", "ローカル Docker は HTTP のみで、独自ドメインの Always Use HTTPS がない")


def run_rate_limit(suite: Suite) -> None:
    time.sleep(61)

    def burst(_: int) -> int:
        status, body, _ = call("POST", "/v1/licenses/verify", token="lk_" + "0" * 32, pace=False)
        return 429 if status == 429 or code_of(body) == "rate_limited" else status

    with ThreadPoolExecutor(max_workers=20) as pool:
        statuses = list(pool.map(burst, range(160)))
    limited = statuses.count(429)
    time.sleep(61)
    status, _, _ = call("GET", "/healthz", pace=False)
    suite.check(
        "UAT-SEC-05",
        limited > 0 and status == 200,
        f"160 件の同時 verify のうち 429 が {limited} 件、61 秒後の healthz HTTP {status}",
    )


def suspend_all(keys: list[str]) -> int:
    count = 0
    for key in keys:
        if key and KEY_RE.fullmatch(key):
            status, _ = admin("licenses/suspend", {"license_key": key})
            count += status == 200
    return count


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    suite = Suite()
    started = datetime.now(JST)
    issued: list[str] = []
    status, body, _ = call("GET", "/healthz", pace=False)
    if status == 429 or code_of(body) == "rate_limited":
        time.sleep(61)
    try:
        ctx = run_api(suite, issued)
        console_checks(suite, ctx, issued)
        run_limits(suite, issued)
        run_rate_limit(suite)
    except Exception as error:  # noqa: BLE001
        suite.record("RUNNER", "不合格", f"{type(error).__name__}: {redact(str(error))}")
    finally:
        stopped = suspend_all(issued)
    finished = datetime.now(JST)
    report = {"started": started.isoformat(), "finished": finished.isoformat(), "suspended": stopped, "results": suite.rows}
    (OUT / "results.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = [
        "# ライセンスサーバー UAT 実施記録（ローカル Docker）",
        "",
        f"- 開始: {started:%Y-%m-%d %H:%M} JST",
        f"- 終了: {finished:%Y-%m-%d %H:%M} JST",
        f"- 対象: {BASE}（docker compose、コミットは実施時点の作業ツリー）",
        f"- 発行した試験ライセンスの停止: {stopped} 件",
        "",
        "| ID | 結果 | 証跡 | 備考 |",
        "|---|---|---|---|",
    ]
    for row in suite.rows:
        lines.append(f"| {row['id']} | {row['result']} | {row['evidence'].replace('|', '/')} | {row['note'].replace('|', '/')} |")
    (OUT / "results.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    failed = [r["id"] for r in suite.rows if r["result"] == "不合格"]
    print(f"failed={len(failed)} {failed}", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
