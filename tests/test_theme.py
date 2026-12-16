from pathlib import Path
import shutil
import subprocess

import pytest
from fastapi.testclient import TestClient

from app import main


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is needed to execute the frontend JavaScript")
def test_christmas_theme_toggle_turns_on_and_off():
    client = TestClient(main.app)
    page = client.get("/")
    assert page.status_code == 200
    assert 'id="theme-toggle"' in page.text
    assert 'aria-pressed="false"' in page.text

    app_script = client.get("/static/app.js").text
    styles = client.get("/static/styles.css").text
    assert 'body[data-theme="christmas"]' in styles
    assert "@media (max-width: 560px)" in styles

    harness = r'''const vm = require("vm");
const assert = require("assert");
class Element {
  constructor() {
    this.listeners = {};
    this.attributes = {};
    this.dataset = {};
    this.value = "";
    this.hidden = false;
    this.children = [];
    this.className = "";
    this.textContent = "";
    this.attributes["aria-pressed"] = "false";
    this.classList = {
      add: (name) => { if (!this.className.split(" ").includes(name)) this.className += `${this.className ? " " : ""}${name}`; },
      remove: (name) => { this.className = this.className.split(" ").filter((item) => item !== name).join(" "); },
    };
  }
  addEventListener(type, callback) { (this.listeners[type] ||= []).push(callback); }
  setAttribute(name, value) { this.attributes[name] = String(value); }
  getAttribute(name) { return this.attributes[name]; }
  replaceChildren(...children) { this.children = children; }
  append(...children) { this.children.push(...children); }
}
const selectors = ["#create-form", "#new-title", "#todo-list", "#todo-count", "#search-input", "#sort-select", "#notice", "#theme-toggle"];
const elements = Object.fromEntries(selectors.map((selector) => [selector, new Element()]));
elements["#sort-select"].value = "created";
elements["#theme-toggle"].textContent = "🎄 Christmas theme: off";
global.document = {
  body: { dataset: {} },
  querySelector: (selector) => elements[selector],
  querySelectorAll: () => [],
  createElement: () => new Element(),
};
global.fetch = async () => ({ ok: true, status: 200, json: async () => [] });
vm.runInThisContext(require("fs").readFileSync(0, "utf8"), { filename: "app.js" });
(async () => {
  const button = elements["#theme-toggle"];
  const click = async () => Promise.all(button.listeners.click.map((handler) => handler()));
  assert.equal(button.getAttribute("aria-pressed"), "false");
  await click();
  assert.equal(document.body.dataset.theme, "christmas");
  assert.equal(button.getAttribute("aria-pressed"), "true");
  assert(button.textContent.includes("on"));
  await click();
  assert.equal(document.body.dataset.theme, "");
  assert.equal(button.getAttribute("aria-pressed"), "false");
  assert(button.textContent.includes("off"));
})().catch((error) => { console.error(error); process.exitCode = 1; });
'''
    result = subprocess.run(
        [shutil.which("node"), "-e", harness],
        input=app_script,
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
