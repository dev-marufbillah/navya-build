#!/usr/bin/env python3
"""Regression checks for the NAVYA New Tab dashboard source patch."""
from __future__ import annotations

import importlib.util
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "apply-branding.py"
spec = importlib.util.spec_from_file_location("navya_branding", SCRIPT)
assert spec and spec.loader
branding = importlib.util.module_from_spec(spec)
spec.loader.exec_module(branding)


def main() -> None:
    source = '''      <div id="searchboxContainer"\n        <ntp-searchbox
            placeholder-text="${this.i18n('searchBoxPlaceholder')}">
        ${this.shortcutsEnabled_ ? html`
          <cr-most-visited id="mostVisited" .theme="${this.theme_?.mostVisited || null}">
        ` : ''}
        ${this.modulesEnabled_ ? html`
'''
    with tempfile.TemporaryDirectory() as directory:
        html = Path(directory) / "app.html"
        html.write_text(source, encoding="utf-8")
        counters = {"applied": 0, "already": 0}
        branding.PENDING_TEXT.clear()
        branding.apply_edits(html, branding.NTP_HTML_EDITS, False, counters)
        branding.commit_pending()
        patched = html.read_text(encoding="utf-8")
        assert "id=\"navyaWelcome\"" in patched
        assert "Explore Beyond." in patched
        assert "id=\"navyaQuickHeading\"" in patched
        assert "id=\"navyaDashboardNotes\"" in patched
        assert 'placeholder-text="Search the web or enter an address"' in patched
        assert "this.i18n('searchBoxPlaceholder')" not in patched

        # The patcher must be idempotent on a second pass.
        counters = {"applied": 0, "already": 0}
        branding.apply_edits(html, branding.NTP_HTML_EDITS, False, counters)
        assert counters["applied"] == 0
        assert counters["already"] == len(branding.NTP_HTML_EDITS)

    assert "#oneGoogleBarStackingContext" in branding.NTP_CSS
    assert "#navyaDashboardNotes" in branding.NTP_CSS
    assert "display: none !important" in branding.NTP_CSS
    print("NAVYA NTP dashboard patch: 1 passed, 0 failed")


if __name__ == "__main__":
    main()
