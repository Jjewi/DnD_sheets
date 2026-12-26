"""Chromium runs the actual HTML/JS. HTTPX forwards requests to the test ASGI app."""

import shutil

import pytest
from playwright.async_api import async_playwright, expect

pytestmark = pytest.mark.browser


@pytest.fixture
async def page(client):
    async def forward(route):
        request = route.request
        result = await client.request(
            request.method,
            request.url,
            headers=await request.all_headers(),
            content=request.post_data_buffer,
        )
        await route.fulfill(
            status=result.status_code, headers=dict(result.headers), body=result.content
        )

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(executable_path=shutil.which("chromium"))
        try:
            page = await browser.new_page()
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            await page.route("**/*", forward)
            page.set_default_timeout(5000)
            yield page
            assert not errors
        finally:
            await browser.close()


async def login_from_page(page, account):
    await page.goto("http://test/")
    await page.fill("#login-username", account["username"])
    await page.fill("#login-password", account["password"])
    await page.click("#login-form button")
    await page.wait_for_url("**/dashboard.html", timeout=5000)


async def test_create_and_reopen_sheet(page, account):
    await page.goto("http://test/")
    await page.click("#register-tab")
    await page.fill("#reg-username", account["username"])
    await page.fill("#reg-email", account["email"])
    await page.fill("#reg-password", account["password"])
    await page.click("#register-form button")
    await expect(page.locator("#login-form")).to_be_visible()
    await login_from_page(page, account)
    await page.click("#create-character")
    await page.fill("#char-name", "Боблин")
    await page.fill("#speed", "0")
    await page.fill("#dexterity", "9")
    await page.click("#inspiration")
    await page.click("#save-btn")
    await page.locator(".character-card").click()
    await expect(page.locator("#char-name")).to_have_value("Боблин")
    await expect(page.locator("#speed")).to_have_value("0")
    await expect(page.locator("#dexterity-mod")).to_have_text("-1")
    await expect(page.locator("#inspiration")).to_be_checked()


async def test_edit_sheet_in_chromium(page, client, account):
    (await client.post("/users/register", json=account)).raise_for_status()
    login = await client.post("/users/login", data=account)
    headers = {"Authorization": "Bearer " + login.json()["access_token"]}
    skills = {"mindfulness": {"proficient": True, "bonus": 1}}
    response = await client.post(
        "/characters/",
        headers=headers,
        json={
            "name": "Эльф <Боб>",
            "speed": 0,
            "experience": 6500,
            "wisdom_score": 14,
            "details": {"skills": skills, "notes": "Карта", "attacks": ["Удар"] * 11},
        },
    )
    response.raise_for_status()
    url = f"/characters/{response.json()['id']}"

    await login_from_page(page, account)
    card = page.locator(".character-card")
    await expect(card.locator("h3")).to_have_text("Эльф <Боб>")
    await card.click()
    await expect(page.locator("#char-name")).to_have_value("Эльф <Боб>")
    await expect(page.locator("#speed")).to_have_value("0")
    await expect(page.locator("#proficiency-bonus")).to_have_value("3")
    await expect(page.locator("#skill-perception-value")).to_have_text("6")
    await expect(page.locator("#passive-wisdom")).to_have_text("16")
    await page.fill("#char-exp", "6499")
    await expect(page.locator("#passive-wisdom")).to_have_text("15")
    await page.fill("#char-name", "Лира")
    await page.click("#save-btn")
    await expect(page.locator(".character-card h3")).to_have_text("Лира")

    saved = (await client.get(url, headers=headers)).json()
    assert saved["speed"] == 0
    assert saved["passive_wisdom"] == 15
    assert saved["details"]["skills"] == skills
    assert saved["details"]["notes"] == "Карта"
    assert saved["details"]["attacks"] == ["Удар"] * 11


async def test_stale_tab_keeps_unsaved_edits(page, player, account):
    sheet = (await player.post("/characters/", json={"name": "Лея", "hp": 10})).json()
    await login_from_page(page, account)
    await page.locator(".character-card").click()
    await expect(page.locator("#char-name")).to_have_value("Лея")
    url = f"/characters/{sheet['id']}"
    (await player.put(url, json={"hp": 5, "version": sheet["version"]})).raise_for_status()
    await page.fill("#char-name", "Мои правки")
    messages = []

    async def accept(dialog):
        messages.append(dialog.message)
        await dialog.accept()

    page.on("dialog", accept)
    async with page.expect_event("dialog"):
        await page.click("#save-btn")
    assert "уже изменён" in messages[0]
    await expect(page.locator("#char-name")).to_have_value("Мои правки")
    saved = (await player.get(url)).json()
    assert (saved["name"], saved["hp"]) == ("Лея", 5)
