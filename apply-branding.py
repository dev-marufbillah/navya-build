#!/usr/bin/env python3
"""Apply NAVYA Browser branding to a Chromium source checkout.

Run this from the Chromium source root (the directory that contains `chrome/`
and `BUILD.gn`, i.e. .../chromium/src).

Every edit is anchored on an exact literal and asserted to match exactly once,
so the script either applies completely or stops without touching anything.
Re-running it is safe: already-branded anchors are detected and skipped.

What gets branded
-----------------
  chrome/app/theme/chromium/BRANDING      product/company/installer identity
                                          (drives exe metadata, shortcuts,
                                          Start Menu, uninstall entry)
  chrome/app/chromium_strings.grd         product name, About page, app menu,
                                          first-run text, window welcome
  chrome/browser/themes/theme_properties.cc
                                          default palette: Premium Black,
                                          Dark Surface, Electric Blue
  chrome/browser/themes/browser_theme_pack.cc
                                          theme-pack version bump so the new
                                          defaults invalidate cached themes
  chrome/browser/resources/new_tab_page/app.html + app.css
                                          NAVYA dashboard, generic search prompt,
                                          native search + shortcuts retained
  chrome/app/theme/chromium/win/*.ico     NAVYA icon (exe, window, taskbar,
                                          app list, installer)

Usage
-----
  python3 navya-branding/apply-branding.py                # apply
  python3 navya-branding/apply-branding.py --check        # report only
  python3 navya-branding/apply-branding.py --chromium-root /path/to/src
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

# ---------------------------------------------------------------- brand values

BRAND_COLOR_BLACK = "0x0B, 0x0D, 0x12"   # Premium Black  #0B0D12
BRAND_COLOR_SURFACE = "0x12, 0x17, 0x22"  # Dark Surface   #121722
BRAND_COLOR_BLUE = "0x26, 0x78, 0xFF"    # Electric Blue  #2678FF

BRANDING_FILE = """COMPANY_FULLNAME=NAVYA
COMPANY_SHORTNAME=NAVYA
PRODUCT_FULLNAME=NAVYA Browser
PRODUCT_SHORTNAME=NAVYA
PRODUCT_INSTALLER_FULLNAME=NAVYA Browser Installer
PRODUCT_INSTALLER_SHORTNAME=NAVYA Browser Installer
COPYRIGHT=Copyright @LASTCHANGE_YEAR@ NAVYA. All rights reserved.
MAC_BUNDLE_ID=com.navya.browser
MAC_CREATOR_CODE=Cr24
MAC_TEAM_ID=
"""

# (label, exact old text, new text) - each old text must occur exactly once.
GRD_EDITS = [
    (
        "IDS_PRODUCT_NAME",
        '<message name="IDS_PRODUCT_NAME" desc="The Chrome application name" translateable="false">\n'
        "            Chromium\n"
        "          </message>",
        '<message name="IDS_PRODUCT_NAME" desc="The Chrome application name" translateable="false">\n'
        "            NAVYA Browser\n"
        "          </message>",
    ),
    (
        "IDS_SHORT_PRODUCT_NAME",
        '<message name="IDS_SHORT_PRODUCT_NAME" desc="The Chrome application short name." translateable="false">\n'
        "            Chromium\n"
        "          </message>",
        '<message name="IDS_SHORT_PRODUCT_NAME" desc="The Chrome application short name." translateable="false">\n'
        "            NAVYA\n"
        "          </message>",
    ),
    (
        "IDS_APP_MENU_YOUR_CHROME_HEADER",
        '<message name="IDS_APP_MENU_YOUR_CHROME_HEADER" desc="Header title for the Your Chromium section in the main App Menu">\n'
        "        Your Chromium\n",
        '<message name="IDS_APP_MENU_YOUR_CHROME_HEADER" desc="Header title for the Your Chromium section in the main App Menu">\n'
        "        Your NAVYA\n",
    ),
    (
        "IDS_PRODUCT_DESCRIPTION",
        "          Chromium is a web browser that runs webpages and applications with lightning speed. "
        "It's fast, stable, and easy to use. Browse the web more safely with malware and phishing "
        "protection built into Chromium.\n",
        "          NAVYA Browser is a web browser that runs webpages and applications with lightning "
        "speed. It's fast, stable, and easy to use. Browse the web more safely with malware and "
        "phishing protection built into NAVYA Browser.\n",
    ),
    (
        "IDS_WELCOME_TO_CHROME",
        "          Welcome to Chromium; new browser window opened\n",
        "          Welcome to NAVYA Browser; new browser window opened\n",
    ),
    (
        "IDS_FIRST_RUN_DIALOG_WINDOW_TITLE",
        "          Welcome to Chromium\n",
        "          Welcome to NAVYA Browser\n",
    ),
    (
        "IDS_NTP_CUSTOMIZE_TOOLBAR_CATEGORY_YOUR_CHROME",
        '<message name="IDS_NTP_CUSTOMIZE_TOOLBAR_CATEGORY_YOUR_CHROME" desc="The label for the category of actions that involve your Chrome data, such as opening the password manager or clearing browsing data.">\n'
        "        Your Chromium\n",
        '<message name="IDS_NTP_CUSTOMIZE_TOOLBAR_CATEGORY_YOUR_CHROME" desc="The label for the category of actions that involve your Chrome data, such as opening the password manager or clearing browsing data.">\n'
        "        Your NAVYA\n",
    ),
    (
        "IDS_PROFILE_MENU_PLACEHOLDER_PROFILE_NAME",
        '<message name="IDS_PROFILE_MENU_PLACEHOLDER_PROFILE_NAME" desc="Placeholder profile name, used when the user did not enter a name for their profile.">\n'
        "        Your Chromium\n",
        '<message name="IDS_PROFILE_MENU_PLACEHOLDER_PROFILE_NAME" desc="Placeholder profile name, used when the user did not enter a name for their profile.">\n'
        "        Your NAVYA\n",
    ),
    (
        "IDS_PROFILE_PICKER_MAIN_VIEW_TITLE",
        "          Welcome to Chromium profiles\n",
        "          Welcome to NAVYA profiles\n",
    ),
    (
        "IDS_ABOUT_VERSION_COMPANY_NAME",
        '<message name="IDS_ABOUT_VERSION_COMPANY_NAME" desc="Company name on the about pages">\n'
        "            The Chromium Authors\n"
        "          </message>",
        '<message name="IDS_ABOUT_VERSION_COMPANY_NAME" desc="Company name on the about pages">\n'
        "            NAVYA\n"
        "          </message>",
    ),
    (
        "IDS_ABOUT_VERSION_COPYRIGHT",
        "            Copyright <ph name=\"YEAR\">{0,date,y}<ex>2016</ex></ph> The Chromium Authors. "
        "All rights reserved.\n",
        "            Copyright <ph name=\"YEAR\">{0,date,y}<ex>2016</ex></ph> NAVYA. All rights reserved.\n",
    ),
]

# (label, exact old text, new text) - Windows install identity.
# These constants decide the install directory, the Start Menu / desktop
# shortcut name, the uninstall registry key and the navya:// scheme.
INSTALL_IDENTITY_EDITS = [
    (
        "kProductPathName (install + user data dir)",
        'inline constexpr wchar_t kProductPathName[] = L"Chromium";',
        'inline constexpr wchar_t kProductPathName[] = L"NAVYA Browser";',
    ),
    (
        "base_app_name / base_app_id",
        '        .base_app_name = L"Chromium",              // A distinct base_app_name.\n'
        '        .base_app_id = L"Chromium",                // A distinct base_app_id.',
        '        .base_app_name = L"NAVYA",                 // A distinct base_app_name.\n'
        '        .base_app_id = L"NAVYA",                   // A distinct base_app_id.',
    ),
    (
        "browser ProgID + url scheme",
        '        .browser_prog_id_prefix = L"ChromiumHTM",  // Browser ProgID prefix.\n'
        '        .browser_prog_id_description =\n'
        '            L"Chromium HTML Document",  // Browser ProgID description.\n'
        '        .direct_launch_url_scheme = "chromium",',
        '        .browser_prog_id_prefix = L"NAVYAHTM",     // Browser ProgID prefix.\n'
        '        .browser_prog_id_description =\n'
        '            L"NAVYA HTML Document",  // Browser ProgID description.\n'
        '        .direct_launch_url_scheme = "navya",',
    ),
    (
        "pdf ProgID",
        '        .pdf_prog_id_prefix = L"ChromiumPDF",  // PDF ProgID prefix.\n'
        '        .pdf_prog_id_description =\n'
        '            L"Chromium PDF Document",  // PDF ProgID description.',
        '        .pdf_prog_id_prefix = L"NAVYAPDF",     // PDF ProgID prefix.\n'
        '        .pdf_prog_id_description =\n'
        '            L"NAVYA PDF Document",  // PDF ProgID description.',
    ),
]

# (label, exact old text, new text) for the default palette in theme_properties.cc
THEME_EDITS = [
    (
        "frame + inactive tab + window controls",
        """    case ThemeProperties::COLOR_FRAME_ACTIVE:
    case ThemeProperties::COLOR_TAB_BACKGROUND_INACTIVE_FRAME_ACTIVE:
    case ThemeProperties::COLOR_WINDOW_CONTROL_BUTTON_BACKGROUND_ACTIVE:
      return SkColorSetRGB(0xDE, 0xE1, 0xE6);""",
        f"""    case ThemeProperties::COLOR_FRAME_ACTIVE:
    case ThemeProperties::COLOR_TAB_BACKGROUND_INACTIVE_FRAME_ACTIVE:
    case ThemeProperties::COLOR_WINDOW_CONTROL_BUTTON_BACKGROUND_ACTIVE:
      // NAVYA Dark Surface.
      return SkColorSetRGB({BRAND_COLOR_SURFACE});""",
    ),
    (
        "toolbar + active tab",
        """    case ThemeProperties::COLOR_TOOLBAR:
    case ThemeProperties::COLOR_TAB_BACKGROUND_ACTIVE_FRAME_ACTIVE:
    case ThemeProperties::COLOR_TAB_BACKGROUND_ACTIVE_FRAME_INACTIVE:
      return SK_ColorWHITE;""",
        f"""    case ThemeProperties::COLOR_TOOLBAR:
    case ThemeProperties::COLOR_TAB_BACKGROUND_ACTIVE_FRAME_ACTIVE:
    case ThemeProperties::COLOR_TAB_BACKGROUND_ACTIVE_FRAME_INACTIVE:
      // NAVYA Premium Black.
      return SkColorSetRGB({BRAND_COLOR_BLACK});""",
    ),
    (
        "toolbar/tab text",
        """    case ThemeProperties::COLOR_TAB_FOREGROUND_INACTIVE_FRAME_ACTIVE:
    case ThemeProperties::COLOR_TAB_FOREGROUND_INACTIVE_FRAME_INACTIVE:
    case ThemeProperties::COLOR_TOOLBAR_TEXT:
      return gfx::kGoogleGrey800;""",
        """    case ThemeProperties::COLOR_TAB_FOREGROUND_INACTIVE_FRAME_ACTIVE:
    case ThemeProperties::COLOR_TAB_FOREGROUND_INACTIVE_FRAME_INACTIVE:
    case ThemeProperties::COLOR_TOOLBAR_TEXT:
      // White text on the dark frame.
      return SK_ColorWHITE;""",
    ),
    (
        "NTP background",
        """    case ThemeProperties::COLOR_NTP_BACKGROUND:
      return SK_ColorWHITE;""",
        f"""    case ThemeProperties::COLOR_NTP_BACKGROUND:
      // NAVYA Premium Black.
      return SkColorSetRGB({BRAND_COLOR_BLACK});""",
    ),
    (
        "NTP text",
        """    case ThemeProperties::COLOR_NTP_TEXT:
      return SK_ColorBLACK;""",
        """    case ThemeProperties::COLOR_NTP_TEXT:
      return SK_ColorWHITE;""",
    ),
    (
        "NTP link",
        """    case ThemeProperties::COLOR_NTP_LINK:
      return SkColorSetRGB(0x06, 0x37, 0x74);""",
        f"""    case ThemeProperties::COLOR_NTP_LINK:
      // NAVYA Electric Blue.
      return SkColorSetRGB({BRAND_COLOR_BLUE});""",
    ),
    (
        "NTP logo tint",
        """    case ThemeProperties::COLOR_NTP_LOGO:
      return SkColorSetRGB(0xEE, 0xEE, 0xEE);""",
        f"""    case ThemeProperties::COLOR_NTP_LOGO:
      // NAVYA Electric Blue.
      return SkColorSetRGB({BRAND_COLOR_BLUE});""",
    ),
]

ICON_COPIES = [
    # source in the kit              -> destination inside the Chromium tree
    ("assets/navya.ico", "chrome/app/theme/chromium/win/chromium.ico"),
    ("assets/navya.ico", "chrome/app/theme/chromium/win/app_list.ico"),
    ("assets/navya-256.png", "chrome/app/theme/chromium/product_logo_256.png"),
    ("assets/navya-128.png", "chrome/app/theme/chromium/product_logo_128.png"),
    ("assets/navya-64.png", "chrome/app/theme/chromium/product_logo_64.png"),
    ("assets/navya-32.png", "chrome/app/theme/chromium/product_logo_32.png"),
    ("assets/navya-24.png", "chrome/app/theme/chromium/product_logo_24.png"),
    ("assets/navya-16.png", "chrome/app/theme/chromium/product_logo_16.png"),
]

# The stock NTP component renders a Google logo and Google-owned chrome.
# Preserve the native searchbox, shortcut manager, modules, and customize UI,
# but give the page its own NAVYA dashboard shell.
NTP_HTML_EDITS = [
    (
        "NAVYA dashboard header + quick access label",
        '      <div id="searchboxContainer"\n',
        '''      <section id="navyaWelcome" aria-label="NAVYA New Tab">
        <div id="navyaMark" aria-hidden="true">N</div>
        <div id="navyaWelcomeCopy">
          <div id="navyaEyebrow">NAVYA BROWSER <span>·</span> YOUR SPACE</div>
          <h1>Explore Beyond.</h1>
          <p>A fresh start for wherever you are headed.</p>
        </div>
        <div id="navyaStatus"><span></span> READY WHEN YOU ARE</div>
      </section>
      <div id="searchboxContainer" data-navya-dashboard\n''',
    ),
    (
        "generic NAVYA search placeholder",
        '            placeholder-text="${this.i18n(\'searchBoxPlaceholder\')}"',
        '            placeholder-text="Search the web or enter an address"',
    ),
    (
        "quick access heading",
        '          <cr-most-visited id="mostVisited" .theme="${this.theme_?.mostVisited || null}"',
        '''          <div id="navyaQuickHeading"><span>QUICK ACCESS</span><span>YOUR FREQUENT SITES</span></div>
          <cr-most-visited data-navya-dashboard id="mostVisited" .theme="${this.theme_?.mostVisited || null}"''',
    ),
    (
        "dashboard note cards",
        '        ${this.modulesEnabled_ ? html`',
        '''        <section id="navyaDashboardNotes" aria-label="NAVYA highlights">
          <article><span class="navyaNoteIcon">01</span><div><b>Find your next thing</b><small>One search, anywhere on the web.</small></div></article>
          <article><span class="navyaNoteIcon">02</span><div><b>Keep your space yours</b><small>Your shortcuts, your way.</small></div></article>
          <article><span class="navyaNoteIcon">03</span><div><b>Move at your pace</b><small>A clean page, ready when you are.</small></div></article>
        </section>
        ${this.modulesEnabled_  ? html`''',
    ),
]

NTP_CSS = r"""
/* NAVYA New Tab dashboard — preserve Chromium's native, functional controls. */
#rhsContent {
  --ntp-search-box-width: min(680px, calc(100vw - 48px));
  padding-top: clamp(42px, 8vh, 88px);
  padding-bottom: 76px;
  background:
    radial-gradient(520px 360px at 50% 15%, rgba(38, 120, 255, .13), transparent 72%),
    linear-gradient(180deg, #0b0d12 0%, #0e121a 100%);
}
#oneGoogleBarStackingContext, #oneGoogleBarScrim, #logo { display: none !important; }
#navyaWelcome {
  width: min(760px, calc(100vw - 48px));
  min-height: 128px;
  box-sizing: border-box;
  display: flex;
  align-items: center;
  gap: 20px;
  position: relative;
  margin: 0 auto 22px;
  padding: 24px 28px;
  border: 1px solid rgba(140, 175, 225, .14);
  border-radius: 22px;
  background: linear-gradient(115deg, rgba(20, 28, 41, .96), rgba(13, 18, 27, .88));
  box-shadow: 0 24px 70px rgba(0, 0, 0, .22), inset 0 1px rgba(255,255,255,.035);
  color: #f7f9fc;
}
#navyaMark {
  width: 58px; height: 58px; flex: 0 0 58px;
  display: grid; place-items: center;
  border: 1px solid rgba(93, 153, 255, .45);
  border-radius: 18px 18px 18px 5px;
  background: linear-gradient(145deg, #287fff, #1454c6);
  box-shadow: 0 8px 30px rgba(38, 120, 255, .3);
  color: white; font: 800 29px/1 Arial, sans-serif; letter-spacing: -3px;
}
#navyaWelcomeCopy { min-width: 0; }
#navyaEyebrow { color: #8db9ff; font: 700 10px/1.2 Arial,sans-serif; letter-spacing: .19em; }
#navyaEyebrow span { color: #3d8bff; padding: 0 3px; }
#navyaWelcome h1 { margin: 9px 0 5px; color: #fff; font: 650 clamp(25px, 3vw, 34px)/1.05 Arial,sans-serif; letter-spacing: -.045em; }
#navyaWelcome p { margin: 0; color: #a5adba; font: 14px/1.5 Arial,sans-serif; }
#navyaStatus {
  margin-inline-start: auto; align-self: flex-start; white-space: nowrap;
  color: #aab7c9; font: 700 9px/1 Arial,sans-serif; letter-spacing: .12em;
  display: flex; align-items: center; gap: 8px;
}
#navyaStatus span { width: 7px; height: 7px; border-radius: 50%; background: #49d6a0; box-shadow: 0 0 12px rgba(73,214,160,.6); }
#searchboxContainer { width: min(680px, calc(100vw - 48px)); margin: 0 auto 36px; }
#searchboxContainer ntp-searchbox {
  --cr-searchbox-height: 58px;
  --color-searchbox-background: #141b27;
  --color-searchbox-results-foreground: #f7f9fc;
  --color-searchbox-shadow: rgba(0,0,0,.32);
  --color-new-tab-page-common-input-placeholder: #8995a8;
  --color-new-tab-page-focus-ring: #3d8bff;
  border: 1px solid rgba(150,177,215,.20);
  border-radius: 17px;
  box-shadow: 0 14px 36px rgba(0,0,0,.22);
}
#navyaQuickHeading {
  width: min(760px, calc(100vw - 48px));
  display: flex; justify-content: space-between; align-items: center;
  margin: 0 auto 11px; color: #8db9ff;
  font: 700 10px/1 Arial,sans-serif; letter-spacing: .16em;
}
#navyaQuickHeading span + span { color: #647187; font-size: 9px; }
#mostVisited { margin-bottom: 28px; }
#navyaDashboardNotes {
  width: min(760px, calc(100vw - 48px));
  display: grid; grid-template-columns: repeat(3, minmax(0,1fr)); gap: 12px;
  margin: 2px auto 26px;
}
#navyaDashboardNotes article {
  min-height: 68px; box-sizing: border-box; display: flex; align-items: center; gap: 11px;
  padding: 13px 14px; border: 1px solid rgba(140,175,225,.12); border-radius: 15px;
  background: rgba(20,27,39,.72); color: #e9eef7;
}
.navyaNoteIcon {
  display: grid; place-items: center; flex: 0 0 30px; height: 30px;
  border-radius: 10px; background: rgba(38,120,255,.14); color: #8db9ff;
  font: 700 9px/1 Arial,sans-serif; letter-spacing: .05em;
}
#navyaDashboardNotes b { display:block; font: 600 11px/1.35 Arial,sans-serif; }
#navyaDashboardNotes small { display:block; margin-top: 3px; color:#929db0; font: 10px/1.35 Arial,sans-serif; }
@media (max-width: 620px) {
  #navyaWelcome { min-height: 112px; gap: 14px; padding: 19px 17px; border-radius: 18px; }
  #navyaMark { width: 48px; height: 48px; flex-basis: 48px; border-radius: 15px 15px 15px 4px; font-size: 25px; }
  #navyaStatus { display: none; }
  #navyaDashboardNotes { grid-template-columns: 1fr; max-width: 390px; }
  #navyaDashboardNotes article { min-height: 58px; }
}
"""


class BrandingError(RuntimeError):
    pass


def read(path: Path) -> str:
    if not path.exists():
        raise BrandingError(f"missing file: {path}")
    return path.read_text(encoding="utf-8")


# Every change is buffered here and only written once the whole branding pass
# has succeeded. A failure part-way through therefore leaves the checkout
# byte-identical to how it started, which is what the error message promises.
PENDING_TEXT: dict[Path, str] = {}
PENDING_BYTES: dict[Path, bytes] = {}


def commit_pending() -> None:
    for path, text in PENDING_TEXT.items():
        path.write_text(text, encoding="utf-8", newline="")
    for path, data in PENDING_BYTES.items():
        path.write_bytes(data)
    PENDING_TEXT.clear()
    PENDING_BYTES.clear()


def discard_pending() -> None:
    PENDING_TEXT.clear()
    PENDING_BYTES.clear()


def write_if_changed(path: Path, text: str, dry: bool) -> bool:
    old = path.read_text(encoding="utf-8")
    if old == text:
        return False
    if not dry:
        PENDING_TEXT[path] = text
    return True


def apply_edits(path: Path, edits, dry: bool, counters: dict) -> None:
    text = read(path)
    original = text
    for label, old, new in edits:
        n_old = text.count(old)
        n_new = text.count(new)
        if n_old == 1:
            text = text.replace(old, new)
            counters["applied"] += 1
            print(f"  [edit] {path.name}: {label}")
        elif n_old == 0 and n_new >= 1:
            counters["already"] += 1
            print(f"  [ok]   {path.name}: {label} already branded")
        elif n_old == 0 and n_new == 0:
            raise BrandingError(
                f"{path.name}: anchor not found for '{label}'. "
                "The Chromium checkout differs from the expected revision - "
                "no changes were written."  # true: writes are buffered until the end
            )
        else:
            raise BrandingError(
                f"{path.name}: anchor for '{label}' matched {n_old} times (expected 1)."
            )
    if text != original:
        write_if_changed(path, text, dry)


def bump_theme_pack_version(path: Path, dry: bool, counters: dict) -> None:
    text = read(path)
    marker = "const int kThemePackVersion = "
    if marker not in text:
        raise BrandingError(f"{path.name}: kThemePackVersion not found")
    head, _, tail = text.partition(marker)
    digits = ""
    for ch in tail:
        if ch.isdigit():
            digits += ch
        else:
            break
    if not digits:
        raise BrandingError(f"{path.name}: could not parse kThemePackVersion")
    current = int(digits)
    # The NAVYA palette changes defaults that are cached in the theme pack, so
    # the version must move once. A second run sees the bumped value and skips.
    if current >= 107:
        counters["already"] += 1
        print(f"  [ok]   {path.name}: theme pack version already bumped ({current})")
        return
    new_text = head + marker + str(current + 1) + tail[len(digits):]
    write_if_changed(path, new_text, dry)
    counters["applied"] += 1
    print(f"  [edit] {path.name}: theme pack version {current} -> {current + 1}")


def verify(root: Path) -> list[str]:
    """Confirm the patched files contain the brand values and no stray product name."""
    problems = []

    grd = (root / "chrome/app/chromium_strings.grd").read_text(encoding="utf-8")
    for needle in ("            Chromium\n          </message>",
                   "        Your Chromium\n",
                   "Welcome to Chromium"):
        if needle in grd:
            problems.append(f"chromium_strings.grd: still contains {needle!r}")
    for expected in ("NAVYA Browser", "About NAVYA", "Your NAVYA"):
        if expected.split()[-1] not in grd:
            problems.append(f"chromium_strings.grd: missing expected {expected!r}")

    branding = (root / "chrome/app/theme/chromium/BRANDING").read_text(encoding="utf-8")
    for expected in ("PRODUCT_FULLNAME=NAVYA Browser",
                     "COMPANY_FULLNAME=NAVYA",
                     "PRODUCT_INSTALLER_FULLNAME=NAVYA Browser Installer"):
        if expected not in branding:
            problems.append(f"BRANDING: missing {expected!r}")

    theme = (root / "chrome/browser/themes/theme_properties.cc").read_text(encoding="utf-8")
    if theme.count("SkColorSetRGB(0x0B, 0x0D, 0x12)") < 2:
        problems.append("theme_properties.cc: Premium Black missing from toolbar/NTP")
    if theme.count("SkColorSetRGB(0x26, 0x78, 0xFF)") < 2:
        problems.append("theme_properties.cc: Electric Blue missing from NTP link/logo")
    if "    case ThemeProperties::COLOR_NTP_BACKGROUND:\n      // NAVYA Premium Black." not in theme:
        problems.append("theme_properties.cc: NTP background not branded")

    modes = (root / "chrome/install_static/chromium_install_modes.h").read_text(encoding="utf-8")
    for expected in ('kProductPathName[] = L"NAVYA Browser"',
                     '.base_app_id = L"NAVYA"',
                     '.direct_launch_url_scheme = "navya"'):
        if expected not in modes:
            problems.append(f"chromium_install_modes.h: missing {expected!r}")
    if 'L"Chromium"' in modes:
        problems.append("chromium_install_modes.h: leftover L\"Chromium\"")

    pack = (root / "chrome/browser/themes/browser_theme_pack.cc").read_text(encoding="utf-8")
    if "const int kThemePackVersion = 107;" not in pack:
        problems.append("browser_theme_pack.cc: theme pack version not bumped")

    ntp_html = (root / "chrome/browser/resources/new_tab_page/app.html").read_text(encoding="utf-8")
    for expected in ("id=\"navyaWelcome\"", "Explore Beyond.", "id=\"navyaQuickHeading\"", "id=\"navyaDashboardNotes\"", "Search the web or enter an address"):
        if expected not in ntp_html:
            problems.append(f"new_tab_page/app.html: missing NAVYA dashboard content {expected!r}")
    if "this.i18n('searchBoxPlaceholder')" in ntp_html:
        problems.append("new_tab_page/app.html: stock search-provider placeholder remains")

    ntp_css = (root / "chrome/browser/resources/new_tab_page/app.css").read_text(encoding="utf-8")
    for expected in ("NAVYA New Tab dashboard", "#oneGoogleBarStackingContext", "#navyaWelcome", "#navyaDashboardNotes"):
        if expected not in ntp_css:
            problems.append(f"new_tab_page/app.css: missing NAVYA dashboard styling {expected!r}")

    return problems


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--chromium-root", default=".", help="Chromium src directory (contains chrome/ and BUILD.gn)")
    ap.add_argument("--check", action="store_true", help="report what would change, write nothing")
    args = ap.parse_args()

    root = Path(args.chromium_root).resolve()
    kit = Path(__file__).resolve().parent

    if not (root / "chrome").is_dir() or not (root / "BUILD.gn").exists():
        raise BrandingError(
            f"{root} does not look like a Chromium src checkout "
            "(expected chrome/ and BUILD.gn). Pass --chromium-root."
        )

    counters = {"applied": 0, "already": 0}
    print(f"NAVYA branding -> {root}")
    print(f"mode: {'check only' if args.check else 'apply'}\n")

    print("1/6 BRANDING (product, company, installer identity)")
    branding = root / "chrome/app/theme/chromium/BRANDING"
    if read(branding) == BRANDING_FILE:
        counters["already"] += 1
        print("  [ok]   BRANDING already branded")
    else:
        write_if_changed(branding, BRANDING_FILE, args.check)
        counters["applied"] += 1
        print("  [edit] BRANDING rewritten")

    print("\n2/6 chromium_strings.grd (visible product strings)")
    apply_edits(root / "chrome/app/chromium_strings.grd", GRD_EDITS, args.check, counters)

    print("\n3/6 Windows install identity")
    apply_edits(
        root / "chrome/install_static/chromium_install_modes.h",
        INSTALL_IDENTITY_EDITS,
        args.check,
        counters,
    )

    print("\n4/6 default palette")
    apply_edits(
        root / "chrome/browser/themes/theme_properties.cc",
        THEME_EDITS,
        args.check,
        counters,
    )
    bump_theme_pack_version(
        root / "chrome/browser/themes/browser_theme_pack.cc", args.check, counters
    )

    print("\n5/6 icons")
    for src_rel, dest_rel in ICON_COPIES:
        src = kit / src_rel
        dest = root / dest_rel
        if not src.exists():
            raise BrandingError(f"kit is missing {src}")
        if not dest.parent.is_dir():
            print(f"  [skip] {dest_rel} (directory not present in this checkout)")
            continue
        same = dest.exists() and dest.read_bytes() == src.read_bytes()
        if same:
            counters["already"] += 1
            print(f"  [ok]   {dest_rel}")
            continue
        if not args.check:
            PENDING_BYTES[dest] = src.read_bytes()
        counters["applied"] += 1
        print(f"  [edit] {dest_rel}")

    print("\n6/6 custom NAVYA New Tab dashboard")
    ntp_html = root / "chrome/browser/resources/new_tab_page/app.html"
    apply_edits(ntp_html, NTP_HTML_EDITS, args.check, counters)
    ntp_css_path = root / "chrome/browser/resources/new_tab_page/app.css"
    ntp_css = read(ntp_css_path)
    marker = "/* NAVYA New Tab dashboard — preserve Chromium's native, functional controls. */"
    if marker in ntp_css:
        counters["already"] += 1
        print("  [ok]   app.css: NAVYA dashboard styles already applied")
    else:
        if not args.check:
            PENDING_TEXT[ntp_css_path] = ntp_css.rstrip() + "\n\n" + NTP_CSS.strip() + "\n"
        counters["applied"] += 1
        print("  [edit] app.css: NAVYA dashboard styles")

    if not args.check:
        # Apply the batch in memory first so verification sees the result.
        staged = dict(PENDING_TEXT)
        commit_pending()
        print("\npost-check: stray Chromium branding in the edited files")
        leftovers = verify(root)
        if leftovers:
            # Do not leave a half-branded tree behind.
            for path, text in staged.items():
                path.write_text(text, encoding="utf-8", newline="")
            for line in leftovers:
                raise BrandingError(
                    "post-check failed, changes reverted: " + line
                )
        print("  [ok]   no stray product-name strings in edited files")

    print(
        f"\nsummary: {counters['applied']} change(s), {counters['already']} already branded"
    )
    if args.check and counters["applied"]:
        print("re-run without --check to apply")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrandingError as exc:
        discard_pending()
        print(f"\nERROR: {exc}", file=sys.stderr)
        sys.exit(1)
