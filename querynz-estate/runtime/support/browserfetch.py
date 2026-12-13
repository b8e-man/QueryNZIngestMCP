#!/usr/bin/env python3
"""Browser-backed fetch transport for the fetchgate (remedy ladder step 1:
fix the fetch layer). A `fetch(url, timeout) -> (status, body, final, headers)`
callable for `fg.open_url(fetch=...)` that answers through a real browser
(patchright, headful under DISPLAY) instead of urllib.

Why (measured): Imperva interstitials against this estate are keyed to the
client fingerprint and egress reputation (worksafe shell carried cip=, the
runtime's own IP). A plain urllib client draws form-1/2 shells under volume
and never solves them; the estate's headful browser reads the same routes
clean and its JS clears an interstitial that does appear (the worksafe lift,
2026-11-25). The gate's contract is untouched: check/pace/hold all still run
in open_url; this supplies only the transport.

Pitfalls honoured (mcp-server-development -> waf-held-source-lift):
- the challenge-wait loop is bounded (5 x 2.5 s) — if the shell does not
  clear, the body goes back and the GATE classifies/holds (one source of
  truth for "challenged"); never silently return a shell as content.
- transport failures RAISE OSError so open_url strikes the host (three in a
  a row holds it) instead of swallowing the page.
- no ctx.request re-reads after solve: cookies can overflow the header
  (analytics denylist lesson) — pages are read via goto + content() only.
"""
import os
import tempfile
import time

#: page titles that mean "not content"
CHALLENGE_TITLES = ("just a moment", "attention required", "access denied",
                    "security challenge", "human verification", "incapsula",
                    "i am human", "click the box", "pardon our interruption")
#: body markers that mean "not content" (real pages can carry the vendor's
#: script marker too — paired with the titles above and the gate's own
#: looks_challenged, a shell that survives the wait still lands as blocked)
INTERACTIVE_MARKS = ("cf-chl", "challenge-platform", "awswafcookiedomainlist",
                     "are you a human", "main-iframe", "incident id")

SOLVE_TRIES = 5
SOLVE_WAIT_MS = 2500
GOTO_TIMEOUT_MS = 45000


class BrowserFetch:
    """One browser context per run; callable as fetch(url, timeout)."""

    def __init__(self, proxy: dict = None, pause_s: float = 1.5, log=print):
        self.proxy = proxy
        self.pause_s = pause_s
        self.log = log
        self._pw = self._ctx = self._pg = None

    # -- lifecycle ---------------------------------------------------------
    def start(self):
        from patchright.sync_api import sync_playwright
        self._pw = sync_playwright().start()
        self._ctx = self._pw.chromium.launch_persistent_context(
            user_data_dir=tempfile.mkdtemp(prefix="bfetch-"),
            headless=False, proxy=self.proxy)
        self._pg = self._ctx.pages[0] if self._ctx.pages else self._ctx.new_page()

    def close(self):
        try:
            if self._ctx is not None:
                self._ctx.close()
            if self._pw is not None:
                self._pw.stop()
        except Exception:  # noqa: BLE001 — teardown never masks a result
            pass
        self._pw = self._ctx = self._pg = None

    # -- challenge detection ----------------------------------------------
    def challenged(self) -> str:
        pg = self._pg
        try:
            t = (pg.title() or "").lower()
        except Exception:  # noqa: BLE001
            return ""
        if any(m in t for m in CHALLENGE_TITLES):
            return "challenge title"
        try:
            body = pg.content()[:8000].lower()
        except Exception:  # noqa: BLE001
            return ""
        if any(m in body for m in INTERACTIVE_MARKS):
            # a solved real page can carry the vendor SCRIPT marker; only the
            # interactive/iframe shells match the marks above
            return "interactive challenge"
        return ""

    # -- the fetch ---------------------------------------------------------
    def __call__(self, url: str, timeout: int = 30):
        if self._pg is None:
            self.start()
        pg = self._pg
        try:
            resp = pg.goto(url, timeout=min(int(timeout * 1000), GOTO_TIMEOUT_MS),
                           wait_until="domcontentloaded")
        except Exception as exc:  # noqa: BLE001
            # transport failure -> OSError so the gate strikes, per contract
            raise OSError(f"browser transport: {type(exc).__name__}: {str(exc)[:120]}") from exc
        status = resp.status if resp is not None else 200
        for _ in range(SOLVE_TRIES):
            if not self.challenged():
                break
            pg.wait_for_timeout(SOLVE_WAIT_MS)
        try:
            body = pg.content().encode("utf-8", "replace")
            headers = dict(resp.headers) if resp is not None else {}
        except Exception as exc:  # noqa: BLE001
            raise OSError(f"browser read: {type(exc).__name__}: {str(exc)[:120]}") from exc
        time.sleep(self.pause_s)
        # the gate's looks_challenged has the final word on a surviving shell:
        # a bounded-wait shell is returned as-is and classified there
        return status, body, pg.url or url, headers
