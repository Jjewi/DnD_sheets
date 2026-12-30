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


async def test_sheet_library_picker(page, account, client):
    (await client.post("/users/register", json=account)).raise_for_status()
    await login_from_page(page, account)
    await page.click("#create-character")
    await page.fill("#char-name", "Лея")
    await page.fill("#dexterity", "13")
    await page.fill("#speed", "0")
    await page.click("#pick-race")
    library = page.frame_locator("#race-dialog iframe")
    await library.locator("#new").click()
    base = library.locator("#base")
    await base.get_by_label("Название расы").fill("Боблин")
    await base.get_by_label("Иллюстрация").set_input_files("static/images/sheet.jpg")
    await expect(base.locator(".portrait img")).to_be_visible()
    await base.get_by_label("Ловкость", exact=True).fill("2")
    await base.get_by_label("Ходьба, фт.").fill("35")
    await base.get_by_label("Языки через запятую").fill("Общий, Боблинский")
    await library.locator("#add-child").click()
    sub = library.locator("#children")
    await sub.get_by_label("Название подвида").fill("Морской боблин")
    await sub.get_by_label("Плавание, фт.").fill("35")
    await sub.get_by_label("Отличия от расы").fill("Живёт у моря")
    await library.locator("#save").click()
    await expect(library.locator("#reader img")).to_be_visible()
    await library.locator("summary").click()
    await library.get_by_text("Выбрать подвид").click()
    await expect(page.locator("#race")).to_have_value("Морской боблин")
    await expect(page.locator("#race-summary")).to_contain_text("Боблинский")
    await expect(page.locator("#char-name")).to_have_value("Лея")
    await expect(page.locator("#speed")).to_have_value("35")
    await expect(page.locator("#dexterity")).to_have_value("15")
    await page.click("#save-btn")
    await page.get_by_text("Библиотека рас").click()
    await page.locator("#results button").click()
    await page.get_by_text("Редактировать").click()
    await page.get_by_label("Название расы").fill("Боблин из леса")
    await page.locator("#base").get_by_label("Ловкость", exact=True).fill("4")
    await page.click("#save")
    await expect(page.locator("#reader h2")).to_have_text("Боблин из леса")
    await page.click("#back")
    await page.locator(".character-card").click()
    await expect(page.locator("#dexterity")).to_have_value("15")
    await page.click("#pick-race")
    await expect(library.locator("#reader h2")).to_have_text("Боблин")
    await library.get_by_text("Выбрать подвид").click()
    await expect(page.locator("#dexterity")).to_have_value("15")
    await expect(page.locator("#race-dialog")).to_be_hidden()
    await page.fill("#wisdom", "17")
    await expect(page.locator("#wisdom")).to_have_value("17")
    await page.click("#clear-race")
    await expect(page.locator("#speed")).to_have_value("0")
    await expect(page.locator("#dexterity")).to_have_value("13")
    await expect(page.locator("#wisdom")).to_have_value("17")


async def test_article_links_and_empty_sections(page, client, account):
    (await client.post("/users/register", json=account)).raise_for_status()
    await login_from_page(page, account)
    await page.get_by_text("Библиотека рас").click()
    await page.click("#new")
    await page.get_by_label("Название расы").fill("Боблины")
    await page.click("#save")
    await expect(page.locator("#reader h2")).to_have_text("Боблины")
    await expect(page.locator("#reader h3")).to_have_count(0)
    await page.click("#new")
    await page.get_by_label("Название расы").fill("Лесной народ")
    field = page.get_by_label("Особенности поведения")
    await field.fill("Охотятся с /раса:бобл")
    await expect(page.locator("#suggestions button")).to_have_count(1)
    await field.press("Enter")
    text = await field.input_value()
    assert "@1|Боблины" in text
    await field.fill(text.replace("Боблины", "Боблинами") + " <b>рядом</b>")
    await page.click("#save")
    link = page.locator("#reader .prose a")
    await expect(link).to_have_text("Боблинами")
    await expect(page.locator("#reader .prose b")).to_have_count(0)
    await link.hover()
    await expect(page.locator("#preview")).to_contain_text("Боблины")


async def test_live_effects_and_source_breakdown(page, account, client):
    (await client.post("/users/register", json=account)).raise_for_status()
    await login_from_page(page, account)
    await page.click("#create-character")
    await page.fill("#char-name", "Тристан")
    await page.fill("#strength", "21")
    await page.click("#show-effects")
    await expect(page.locator("#base-strength")).to_have_value("21")
    await page.fill("#effect-name", "Перчатки")
    await page.select_option("#effect-op", "OVERRIDE")
    await page.fill("#effect-value", "19")
    await page.check('#effect-targets [value="strength"]')
    await page.click("#effect-form button")
    await expect(page.locator("#row-strength")).to_contain_text("Перчатки")
    await expect(page.locator("#strength")).to_have_value("19")
    await expect(page.locator("#strength-mod")).to_have_text("4")
    await expect(page.locator("#effect-list")).to_contain_text("Перчатки")
    await page.fill("#manual-strength", "2")
    await page.press("#manual-strength", "Tab")
    await expect(page.locator("#row-strength td").nth(3)).to_have_text("23")
    await page.click("#close-effects")
    await page.click("#save-btn")
    await page.locator(".character-card").click()
    await expect(page.locator("#strength")).to_have_value("19")
    await page.click("#show-effects")
    await page.get_by_role("checkbox", name="Перчатки").uncheck()
    await expect(page.locator("#strength")).to_have_value("23")
    await expect(page.locator("#strength-mod")).to_have_text("6")
    await page.fill("#effect-name", "Петля")
    await page.select_option("#effect-op", "EQUAL")
    await page.select_option("#effect-ref", "walk")
    await page.check('#effect-targets [value="walk"]')
    await page.click("#effect-form button")
    await expect(page.locator("#effect-error")).to_contain_text("Цикл")
    await expect(page.locator("#effect-list input")).to_have_count(1)
    await page.click("#close-effects")
    await page.click("#save-btn")
    await page.locator(".character-card").click()
    await expect(page.locator("#strength")).to_have_value("23")


async def test_live_speed_dependency_and_manual_delta(page, account, player):
    (
        await player.post(
            "/library/races",
            json={
                "name": "Моряк",
                "traits": "Волны <b>зовут</b>",
                "mechanics": {
                    "walk": 35,
                    "climb": 10,
                    "fly": 15,
                    "swim": "walk",
                    "bonuses": {"dexterity": 2},
                },
            },
        )
    ).raise_for_status()
    await login_from_page(page, account)
    await page.click("#create-character")
    await page.fill("#char-name", "Дора")
    await page.fill("#dexterity", "14")
    await page.fill("#features-traits", "Личная заметка")
    await page.click("#pick-race")
    library = page.frame_locator("#race-dialog iframe")
    await library.locator("#results button").click()
    await library.get_by_text("Выбрать расу").click()
    await expect(page.locator("#dexterity")).to_have_value("16")
    await page.click("#race-traits summary")
    await expect(page.locator("#traits-content")).to_have_text("Волны <b>зовут</b>")
    await expect(page.locator("#traits-content b")).to_have_count(0)
    await page.fill("#speed", "40")
    await expect(page.locator("#swim")).to_have_value("40")
    await expect(page.locator("#fly")).to_have_value("15")
    await expect(page.locator("#climb")).to_have_value("10")
    await page.fill("#dexterity", "18")
    await page.click("#save-btn")
    await page.locator(".character-card").click()
    await expect(page.locator("#dexterity")).to_have_value("18")
    await page.click("#clear-race")
    await expect(page.locator("#dexterity")).to_have_value("16")
    await expect(page.locator("#speed")).to_have_value("35")
    await expect(page.locator("#swim")).to_have_value("0")
    await expect(page.locator("#features-traits")).to_have_value("Личная заметка")
