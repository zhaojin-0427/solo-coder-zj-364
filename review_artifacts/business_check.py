from pathlib import Path
import base64
import json
import sys

from playwright.sync_api import expect, sync_playwright


root = Path.cwd()
art = root / "review_artifacts"
(art / "a").mkdir(parents=True, exist_ok=True)
(art / "b").mkdir(parents=True, exist_ok=True)

png = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/p9sAAAAASUVORK5CYII="
)
for pth in [art / "a" / "sample.png", art / "b" / "sample.png"]:
    pth.write_bytes(png)

results = {"success_checks": [], "failures": []}

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.goto("http://127.0.0.1:8765/index.html")
    page.evaluate("localStorage.clear(); location.reload()")
    page.wait_for_load_state("domcontentloaded")

    if page.locator(".empty-state").is_visible() and page.locator("#btn-delete-selected").is_disabled():
        results["success_checks"].append("empty state renders and batch delete is disabled at zero selection")

    page.set_input_files("#file-input", [str(art / "a" / "sample.png"), str(art / "b" / "sample.png")])
    expect(page.locator(".image-card")).to_have_count(2, timeout=5000)
    names = page.locator(".image-name").all_inner_texts()
    results["uploaded_names"] = names
    if names == ["sample.png", "sample_1.png"]:
        results["success_checks"].append("multi-image upload works and duplicate upload names are auto-disambiguated")

    page.locator(".image-thumbnail").first.click()
    page.wait_for_function("document.querySelector('#modal-preview').classList.contains('show')")
    page.locator("#zoom-in").click()
    if page.locator("#zoom-level").inner_text() == "125%":
        results["success_checks"].append("single image preview opens and zoom control changes zoom level")
    page.locator("#close-preview-modal").click()

    page.locator(".image-card").first.hover()
    page.locator(".image-checkbox").first.click(force=True)
    selected_count = page.locator("#selected-count").inner_text() if page.locator("#selected-info").is_visible() else "0"
    checkbox_checked = page.locator(".image-checkbox").first.is_checked()
    results["selection_after_user_click"] = {
        "selected_count": selected_count,
        "checkbox_checked": checkbox_checked,
        "delete_button_disabled": page.locator("#btn-delete-selected").is_disabled(),
    }

    page.locator("#btn-add-category").click()
    page.locator("#category-input").fill("作品")
    page.locator("#confirm-add-category").click()
    expect(page.locator(".category-tab", has_text="作品")).to_be_visible()
    page.locator(".category-tab", has_text="作品").click()
    if "作品" in page.locator(".category-tab.active").inner_text():
        results["success_checks"].append("custom category can be added and browsed")

    page.reload()
    page.wait_for_load_state("domcontentloaded")
    active_after_reload = page.locator(".category-tab.active").inner_text()
    results["active_after_reload"] = active_after_reload
    if "作品" not in active_after_reload:
        results["failures"].append(
            "after reloading while browsing category 作品, active category resets to 全部 instead of restoring the last browsing category"
        )

    delete_category_controls = page.locator("button, .category-tab, .category-add").evaluate_all(
        "els => els.map(e => e.innerText || e.title || e.getAttribute('aria-label') || '').filter(t => /删除分类|删除.*作品|移除分类|×|刪除分類/.test(t))"
    )
    results["category_controls"] = {
        "tabs": page.locator(".category-tab").all_inner_texts(),
        "add": page.locator("#btn-add-category").inner_text(),
        "delete_controls": delete_category_controls,
    }
    if not delete_category_controls:
        results["failures"].append(
            "custom category 作品 has no visible delete-category entry, so the required delete-category confirmation and image disposition flow cannot be reached"
        )

    page.locator(".category-tab", has_text="全部").click()
    page.locator(".action-btn.rename").nth(1).click(force=True)
    page.locator("#rename-input").fill("sample")
    page.locator("#confirm-rename").click()
    if page.locator("#rename-error").is_visible():
        results["success_checks"].append("renaming to an existing file name is blocked with an inline error")

    results["localStorage"] = {
        "image_count": page.evaluate("JSON.parse(localStorage.getItem('image_manager_images')).length"),
        "categories": page.evaluate("JSON.parse(localStorage.getItem('image_manager_categories'))"),
        "stored_current_category": page.evaluate("localStorage.getItem('image_manager_current_category')"),
    }
    if results["localStorage"]["image_count"] == 2 and "作品" in results["localStorage"]["categories"]:
        results["success_checks"].append("image index and category list are saved in localStorage")
    browser.close()

(art / "business_verification.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(results, ensure_ascii=False, indent=2))
sys.exit(1 if results["failures"] else 0)
