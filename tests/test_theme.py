from fastapi.testclient import TestClient

from app import main


def test_christmas_theme_can_be_toggled_without_persisting():
    client = TestClient(main.app)

    page = client.get("/")
    assert page.status_code == 200
    assert 'id="theme-toggle"' in page.text
    assert 'aria-pressed="false"' in page.text

    script = client.get("/static/app.js").text
    assert 'themeToggle.addEventListener("click"' in script
    assert 'document.body.dataset.theme = enabled ? "christmas" : ""' in script

    styles = client.get("/static/styles.css").text
    assert 'body[data-theme="christmas"]' in styles
    assert "@media (max-width: 560px)" in styles
