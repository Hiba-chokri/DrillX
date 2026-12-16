"""Phone notifications: noticeSlot from static/js/notice.js (run through Node) and the CSS/JS contract around the toast."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
MODULE = ROOT / "static" / "js" / "notice.js"
CSS_DIR = ROOT / "static" / "css"

needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is not installed")


def run_js(checks):
    result = subprocess.run(["node", "--input-type=module"], capture_output=True, text=True,
                            input=MODULE.read_text(encoding="utf-8") + "\n" + checks)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def slot(tops, **options):
    options = {"top": 50, "bottom": 350, "height": 60, "focus": 215, **options}
    return run_js(f"console.log(JSON.stringify(noticeSlot({json.dumps(tops)}, {json.dumps(options)})));")


@needs_node
def test_empty_list_has_no_slot():
    assert slot([]) == -1


@needs_node
def test_picks_the_fully_visible_place_closest_to_the_focus():
    # 0 and 300 are not fully visible (300 + 60 > 350); 100 and 200 are
    assert slot([0, 100, 200, 300]) == 2
    assert slot([0, 100, 200, 300], focus=90) == 1


@needs_node
def test_partly_visible_place_is_not_chosen_while_a_fully_visible_one_exists():
    assert slot([40, 100], focus=40) == 1                    # 40 is clipped by the top edge
    assert slot([300, 100], focus=340) == 1                  # 300 is clipped by the bottom edge


@needs_node
def test_place_touching_both_edges_is_visible():
    assert slot([50], top=50, bottom=110, height=60) == 0
    assert slot([50, 51], top=50, bottom=110, height=60, focus=51) == 0


@needs_node
def test_nothing_visible_picks_the_place_closest_to_the_band():
    assert slot([-500, -300, 900]) == 1
    assert slot([-500, 600, 900]) == 1
    assert slot([5000]) == 0


# --- CSS and app.js contract --------------------------------------------------------------------------------

def _strip(css):
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def _blocks(css, start=0, end=None):
    """Yield (prelude, body, nested) for each top-level block of `css[start:end]`."""
    end = len(css) if end is None else end
    i = start
    while i < end:
        j = css.find("{", i, end)
        if j < 0:
            return
        depth, k = 1, j + 1
        while depth and k < end:
            depth += {"{": 1, "}": -1}.get(css[k], 0)
            k += 1
        yield css[i:j].strip(), css[j + 1:k - 1], (j + 1, k - 1)
        i = k


def _rules(css):
    """Flat list of (media_prelude_or_None, selector, declarations dict)."""
    out = []
    for prelude, body, (s, e) in _blocks(css):
        if prelude.startswith("@media"):
            for inner, inner_body, _ in _blocks(css, s, e):
                out.extend((prelude, sel.strip(), _declarations(inner_body)) for sel in inner.split(","))
        elif not prelude.startswith("@"):
            out.extend((None, sel.strip(), _declarations(body)) for sel in prelude.split(","))
    return out


def _declarations(body):
    return {k.strip(): v.strip().replace("!important", "").strip()
            for k, v in (d.split(":", 1) for d in body.split(";") if ":" in d)}


def _all_rules():
    rules = []
    for path in sorted(CSS_DIR.glob("*.css")):
        rules += [(path.name, *rule) for rule in _rules(_strip(path.read_text(encoding="utf-8")))]
    return rules


def test_inline_toast_takes_its_own_space_in_the_page_flow():
    rules = [r for r in _all_rules() if r[0] == "workspace.css" and r[2] == "#toast.inline"]
    assert rules, "workspace.css needs a `#toast.inline` rule"
    assert any(decl.get("position") == "static" for *_, decl in rules)
    assert all("z-index" not in decl for *_, decl in rules)


def test_phone_media_queries_do_not_pin_the_plain_toast():
    pinned = []
    for sheet, media, selector, decl in _all_rules():
        if media and "max-width" in media and re.search(r"(^|\s)#toast$", selector):
            if decl.get("position") in {"fixed", "absolute", "sticky"} or {"top", "bottom", "inset"} & set(decl):
                pinned.append((sheet, media, selector, decl))
    assert pinned == []


def test_css_rule_parser_finds_the_known_toast_rule():
    # guards the parser used above: the base toast rule is fixed in styles.css
    base = [d for sheet, media, sel, d in _all_rules() if sheet == "styles.css" and media is None and sel == "#toast"]
    assert base and base[0].get("position") == "fixed"


APP = (ROOT / "static" / "js" / "app.js").read_text(encoding="utf-8")

# The notification code of app.js itself, run with a stand-in for the page. Time moves only when a test says so.
PAGE = """
let now = 0, timers = [], listeners = {}, placed = 0, appended = 0, scrolled = 0, top = 300;
const setTimeout = (run, ms) => { timers.push({run, at: now + ms}); return timers.length; };
const clearTimeout = id => { if (timers[id - 1]) timers[id - 1].run = null; };
const performance = {now: () => now};
const wait = ms => { for (const end = now + ms; ;) {
  const next = timers.filter(t => t.run && t.at <= end).sort((a, b) => a.at - b.at)[0];
  if (!next) { now = end; return; }
  now = next.at; const {run} = next; next.run = null; run(); } };
const addEventListener = (name, run) => { listeners[name] = run; };
const matchMedia = query => ({matches: PHONE, query});
const names = new Set();
const box = {hidden: true, textContent: '', nextElementSibling: {getBoundingClientRect: () => ({top: box.hidden ? top : top + 62})},
  set className(v) { names.clear(); v.split(' ').filter(Boolean).forEach(n => names.add(n)); },
  classList: {toggle: (n, on) => on ? names.add(n) : names.delete(n), contains: n => names.has(n)},
  getBoundingClientRect: () => ({top, bottom: top + 62}), scrollIntoView() {}};
const $ = () => box, document = {body: {append() { appended++; }}, querySelector: () => null}, window = {scrollBy: (x, y) => { scrolled += y; }};
const placeNotice = () => { placed++; return true; };
"""


def run_toast(checks, phone=True):
    source = re.search(r"let toastTimer;\n.*?(?=async function api\()", APP, re.S)[0]
    result = subprocess.run(["node", "--input-type=module"], capture_output=True, text=True,
                            input=f"const PHONE = {json.dumps(phone)};\n" + PAGE + source + checks)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


@needs_node
def test_phone_notification_is_placed_in_the_page_and_the_desktop_one_is_not():
    checks = "toast('Saved.', true); console.log(JSON.stringify([placed, appended, [...names].sort(), box.hidden, box.textContent]));"
    assert run_toast(checks) == [1, 0, ["error", "inline"], False, "Saved."]
    assert run_toast(checks, phone=False) == [0, 1, ["error"], False, "Saved."]


@needs_node
def test_notification_closes_by_itself():
    assert run_toast("toast('Saved.'); wait(4400); const open = !box.hidden; wait(200); console.log(JSON.stringify([open, box.hidden]));") == [True, True]


@needs_node
def test_phone_notification_waits_for_a_press_so_the_chart_does_not_move_under_the_finger():
    got = run_toast("""toast('Saved.'); wait(4000); listeners.pointerdown(); wait(3000); const held = !box.hidden;
    listeners.pointerup(); wait(500); const after = !box.hidden; wait(1500);
    console.log(JSON.stringify([held, after, box.hidden]));""")
    assert got == [True, True, True]


@needs_node
def test_phone_notification_above_the_screen_closes_without_moving_the_view():
    assert run_toast("top = -400; toast('Saved.'); wait(5000); console.log(JSON.stringify([box.hidden, scrolled]));") == [True, -62]
    assert run_toast("toast('Saved.'); wait(5000); console.log(JSON.stringify([box.hidden, scrolled]));") == [True, 0]


def test_phone_notifications_cover_small_and_touch_screens_and_stay_above_the_value_bar():
    query = re.search(r"const inPage=matchMedia\('([^']+)'\)", APP)[1]
    assert "(max-width: 820px)" in query and "(pointer: coarse)" in query          # also a phone turned sideways
    inline = [decl for *_, selector, decl in _all_rules() if selector == "#toast.inline"]
    assert any("scroll-margin" in decl for decl in inline)                          # the fixed bar is 64 px high


def test_icon_only_new_acquisition_button_hides_its_text_at_every_phone_width():
    # its invisible label used to make the page 25 px too wide between 681 and 820 px
    rule = [d for sheet, media, selector, d in _all_rules()
            if sheet == "review.css" and media == "@media (max-width: 820px)" and selector.endswith("#new-file")]
    assert any(d.get("width") == "44px" and d.get("font-size") == "0" for d in rule)
