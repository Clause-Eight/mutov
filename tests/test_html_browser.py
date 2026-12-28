"""The page in a real browser. Skipped unless Playwright and its headless Chromium are installed:
uv run --with pytest --with playwright pytest tests/test_html_browser.py
"""

import pytest

from test_html import changed_page, mutant, page_of
from mutov.model import Status

sync_api = pytest.importorskip("playwright.sync_api")

FILES = {
    "src/a.js": ({n: 1 for n in range(1, 60)}, [mutant(5), mutant(5), mutant(40), mutant(7, Status.KILLED)]),
    "src/lib/b.js": ({1: 1, 2: 0}, [mutant(1)]),
}
SOURCES = {"src/a.js": "let a = 1;\n" * 60, "src/lib/b.js": "b\nc\n"}


@pytest.fixture(scope="module")
def chromium():
    with sync_api.sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch()
        except sync_api.Error as error:
            pytest.skip(f"no browser: {error.message.splitlines()[0]}")
        yield browser
        browser.close()


@pytest.fixture
def open_page(chromium, tmp_path):
    contexts = []

    def go(text, place="", **options):
        (tmp_path / "r.html").write_text(text)
        context = chromium.new_context(**options)
        contexts.append(context)
        page = context.new_page()
        page.problems = []
        page.on("console", lambda message: page.problems.append(message.text))
        page.on("pageerror", lambda error: page.problems.append(str(error)))
        page.on("request", lambda request: page.problems.append(request.url)
                if not request.url.startswith(("file:", "data:")) else None)
        page.goto(f"file://{tmp_path / 'r.html'}{place}")
        return page

    yield go
    for context in contexts:
        context.close()


def place(page):
    return page.evaluate("location.hash")


def test_keys_step_through_missed_changes_and_files(open_page):
    page = open_page(page_of(FILES, SOURCES))
    seen = []
    for key in "nnnnpp":
        page.keyboard.press(key)
        seen.append(place(page))
    assert seen == ["#f1-5", "#f1-40", "#f2-1", "#f2-1", "#f1-40", "#f1-5"]
    sync_api.expect(page.locator("#f1 output")).to_have_text("Line 1 of 2 with missed changes")
    assert page.evaluate("document.activeElement.getAttribute('aria-label')") == "Line 5"
    assert page.title().startswith("a.js - ") and page.problems == []


def test_buttons_step_and_say_when_there_is_no_more(open_page):
    page = open_page(page_of(FILES, SOURCES), "#f2")
    page.get_by_role("button", name="Next missed change").click()
    assert place(page) == "#f2-1"
    page.get_by_role("button", name="Next missed change").click()
    assert place(page) == "#f2-1"
    assert page.locator("#f2 output").inner_text() == "No more missed changes"


def test_keys_can_be_turned_off_for_good(open_page):
    page = open_page(page_of(FILES, SOURCES), "#f1")
    page.locator("#f1").get_by_label("Keys n, p").uncheck()
    page.keyboard.press("n")
    assert place(page) == "#f1"
    page.reload()
    assert not page.locator("#f1").get_by_label("Keys n, p").is_checked()
    page.keyboard.press("n")
    assert place(page) == "#f1"
    page.locator("#f1").get_by_label("Keys n, p").check()
    page.keyboard.press("n")  # the focus is still on the switch
    assert place(page) == "#f1-5"
    assert page.locator("#f2 input.keys").evaluate("one => one.checked") and page.problems == []


def test_filter(open_page):
    page = open_page(page_of(FILES, SOURCES), "#all")
    field = page.locator("#all").get_by_label("Filter files")
    field.press_sequentially("LIB/n")  # n is text here, not a step
    assert place(page) == "#all" and page.locator("#all tbody tr:visible").count() == 0
    field.fill("lib")
    assert page.locator("#all tbody tr:visible").count() == 1
    assert page.locator("#all output").inner_text() == "1 of 2 shown"
    field.fill("")
    assert page.locator("#all tbody tr:visible").count() == 2


def test_sorting(open_page):
    page = open_page(page_of(FILES, SOURCES), "#all")
    names = page.locator("#all tbody a")
    assert names.all_inner_texts() == ["a.js", "lib/b.js"]
    head = page.locator("#all").get_by_role("button", name="Lines", exact=True)
    head.click()
    assert names.all_inner_texts() == ["a.js", "lib/b.js"]
    head.click()
    assert names.all_inner_texts() == ["lib/b.js", "a.js"]


def test_caught_changes_open_together(open_page):
    page = open_page(page_of(FILES, SOURCES), "#f1")
    page.get_by_role("button", name="Show the 1 they caught").click()
    assert page.locator("#f1 .mutant.caught:visible").count() == 1
    assert page.get_by_role("button", name="Hide the 1 they caught").is_visible()


def test_reading_and_browsing_without_the_script(open_page):
    page = open_page(page_of(FILES, SOURCES), java_script_enabled=False)
    assert page.locator("button:visible, input:visible").count() == 0
    page.get_by_role("link", name="Missed changes").click()
    page.get_by_role("link", name="a.js:40").click()
    assert page.locator("#f1").is_visible() and not page.locator(".start").is_visible()
    page.get_by_role("link", name="src", exact=True).click()
    assert page.locator(".start").is_visible()


@pytest.mark.parametrize("has_script", [True, False])
def test_a_weak_line_that_no_test_reaches(open_page, has_script):
    files = FILES | {"src/c.js": ({1: 1, 2: 1}, [mutant(2, Status.NO_COVERAGE)])}
    page = open_page(page_of(files, SOURCES | {"src/c.js": "c\nd\n"}), "#missed", java_script_enabled=has_script)
    row = page.get_by_role("row").filter(has=page.get_by_role("link", name="c.js:2"))
    assert row.count() == 1 and row.get_by_role("cell").count() == 2
    sync_api.expect(row).to_contain_text("Tests still pass, because none of them reaches 1 change on this line")
    if has_script:
        page.locator("#missed").get_by_label("Filter files").fill("c.js")
        assert page.locator("#missed tbody tr:visible").count() == 1
    row.get_by_role("link").press("Enter")
    assert place(page) == "#f2-2" and page.locator("#f2").is_visible()
    sync_api.expect(page.locator("#f2-2")).to_contain_text("No test was run")
    assert page.problems == []


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_the_text_of_such_a_line_has_contrast_and_fits(open_page, scheme):
    files = {"src/c.js": ({1: 1}, [mutant(1, Status.NO_COVERAGE)])}
    page = open_page(page_of(files), "#missed", viewport={"width": 320, "height": 800}, color_scheme=scheme)
    text = page.locator("#missed .mutant .text")
    # WCAG 2.2, 1.4.3 and 1.4.10. The colours are those of the page, which test_html.py measures.
    ink, body = (one.evaluate("one => getComputedStyle(one).color") for one in (text, page.locator("body")))
    assert ink == body and page.evaluate("document.documentElement.scrollWidth") <= 320


def test_the_whole_file_can_be_unfolded_without_the_script(open_page):
    page = open_page(changed_page({10}), "#f1", java_script_enabled=False)
    assert page.locator("#f1 .code tbody tr:visible").count() == 9  # 7 lines and 2 folds
    page.get_by_label("Whole file").check()
    assert page.locator("#f1 .code tbody tr:visible").count() == 30


@pytest.mark.parametrize("name", ["", "#all", "#missed", "#d1", "#f1"])
def test_a_narrow_screen_does_not_scroll_sideways(open_page, name):
    page = open_page(page_of(FILES, SOURCES), name, viewport={"width": 400, "height": 800})
    assert page.evaluate("document.documentElement.scrollWidth") <= 400


def test_print_leaves_out_the_controls(open_page):
    page = open_page(page_of(FILES, SOURCES), "#f1")
    page.emulate_media(media="print")
    assert page.locator("button:visible").count() == 0
    assert page.locator("#f1 .mutant:visible").count() == 3


@pytest.mark.parametrize("width", [1280, 400])
def test_controls_are_high_enough_to_hit(open_page, width):
    """WCAG 2.2, 2.5.8: at least 24 by 24 pixels."""
    page = open_page(page_of(FILES, SOURCES), "#f1", viewport={"width": width, "height": 800})
    for control in page.locator("#f1 summary, #f1 .step").all():
        box = control.bounding_box()
        assert box["height"] >= 24 and box["width"] >= 24
