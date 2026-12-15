import shutil
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from app import main

client = TestClient(main.app)


@pytest.fixture(autouse=True)
def _clean_state():
    main.reset()
    yield
    main.reset()


def test_frontend_and_assets_are_served():
    page = client.get("/")
    assert page.status_code == 200
    assert "text/html" in page.headers["content-type"]
    assert 'id="create-form"' in page.text
    assert 'id="todo-list"' in page.text

    for asset, content_type in [
        ("styles.css", "text/css"),
        ("app.js", "javascript"),
    ]:
        response = client.get(f"/static/{asset}")
        assert response.status_code == 200
        assert content_type in response.headers["content-type"]
        assert response.text


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is needed to execute the frontend JavaScript")
def test_frontend_controls_work_with_existing_todo_api():
    """Drive the shipped UI in Node, forwarding its requests to the real FastAPI app."""
    app_script = (Path(__file__).parents[1] / "app" / "static" / "app.js").read_text()
    initial_list_captured = threading.Event()
    release_initial_list = threading.Event()
    sort_request_captured = threading.Event()
    first_list_request = True
    request_lock = threading.Lock()

    class ApiProxyHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            nonlocal first_list_request
            if self.path == "/__ready":
                assert initial_list_captured.wait(timeout=5), "initial list request did not start"
                self._respond(200, b"ready")
                return
            if self.path == "/__release":
                release_initial_list.set()
                self._respond(200, b"released")
                return

            parsed_path = urlsplit(self.path)
            if parsed_path.path == "/todos" and parse_qs(parsed_path.query).get("sort_by") == ["title"]:
                sort_request_captured.set()

            hold_response = False
            if self.path == "/todos":
                with request_lock:
                    if first_list_request:
                        first_list_request = False
                        hold_response = True
            self._forward(hold_response=hold_response)

        def do_POST(self):
            self._forward()

        def do_PATCH(self):
            self._forward()

        def do_DELETE(self):
            self._forward()

        def _respond(self, status_code, content):
            self.send_response(status_code)
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def _forward(self, hold_response=False):
            length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(length) if length else None
            response = client.request(
                self.command,
                self.path,
                content=body,
                headers={
                    key: value
                    for key, value in self.headers.items()
                    if key.lower() == "content-type"
                },
            )
            content = response.content
            if hold_response:
                initial_list_captured.set()
                assert release_initial_list.wait(timeout=5), "initial list response was not released"
            self.send_response(response.status_code)
            if "content-type" in response.headers:
                self.send_header("Content-Type", response.headers["content-type"])
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def log_message(self, format, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), ApiProxyHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        harness = r'''const vm = require("vm");
const assert = require("assert");
class Element {
  constructor(tag = "div") {
    this.tagName = tag; this.children = []; this.listeners = {}; this.attributes = {};
    this.dataset = {}; this.hidden = false; this.value = ""; this.className = ""; this.textContent = "";
  }
  get classList() {
    return {
      add: (...names) => { this.className = [...new Set([...this.className.split(" ").filter(Boolean), ...names])].join(" "); },
      remove: (...names) => { this.className = this.className.split(" ").filter((name) => name && !names.includes(name)).join(" "); },
      toggle: (name, force) => { const has = this.className.split(" ").includes(name); const enabled = force === undefined ? !has : force; if (enabled) this.classList.add(name); else this.classList.remove(name); return enabled; },
      contains: (name) => this.className.split(" ").includes(name),
    };
  }
  append(...items) { for (const item of items) { item.parent = this; this.children.push(item); } }
  replaceChildren(...items) { this.children = []; this.append(...items); }
  replaceWith(item) { const index = this.parent.children.indexOf(this); item.parent = this.parent; this.parent.children[index] = item; }
  addEventListener(type, callback) { (this.listeners[type] ||= []).push(callback); }
  async dispatch(type, event = {}) { event.preventDefault ||= () => {}; event.target ||= this; return Promise.all((this.listeners[type] || []).map((callback) => callback(event))); }
  setAttribute(name, value) { this.attributes[name] = String(value); }
  getAttribute(name) { return this.attributes[name]; }
  focus() {}
  select() {}
  querySelector(selector) { return this.children.find((child) => selector === ".todo-title" && child.classList.contains("todo-title")) || null; }
}
const elements = {
  "#create-form": new Element("form"), "#new-title": new Element("input"),
  "#todo-list": new Element("section"), "#todo-count": new Element("span"),
  "#search-input": new Element("input"), "#sort-select": new Element("select"), "#notice": new Element("div"),
};
const tabs = ["all", "true", "false"].map((filter) => { const tab = new Element("button"); tab.className = "filter-tab"; tab.dataset.filter = filter; return tab; });
global.document = {
  querySelector: (selector) => elements[selector],
  querySelectorAll: (selector) => selector === ".filter-tab" ? tabs : [],
  createElement: (tag) => new Element(tag),
};
const originalFetch = global.fetch;
global.fetch = (url, options = {}) => originalFetch(new URL(url, process.argv[1]), options);
vm.runInThisContext(require("fs").readFileSync(0, "utf8"), { filename: "app.js" });
const rows = () => elements["#todo-list"].children.filter((child) => child.classList.contains("todo-item"));
const button = (row, label) => row.children[3].children.find((item) => item.getAttribute("aria-label") === label);
const tick = () => new Promise((resolve) => setTimeout(resolve, 10));
const waitFor = async (predicate, message) => {
  for (let attempt = 0; attempt < 100 && !predicate(); attempt++) await tick();
  assert(predicate(), message);
};
(async () => {
  await originalFetch(new URL("/__ready", process.argv[1]));
  for (const invalidTitle of ["", "x".repeat(201), "😀".repeat(201)]) {
    elements["#new-title"].value = invalidTitle; await elements["#create-form"].dispatch("submit");
    assert(elements["#notice"].textContent.includes("between 1 and 200 characters"));
  }
  elements["#new-title"].value = "zebra task"; await elements["#create-form"].dispatch("submit");
  elements["#new-title"].value = "Apple task"; await elements["#create-form"].dispatch("submit");
  assert.equal(rows().length, 2);
  await originalFetch(new URL("/__release", process.argv[1]));
  await new Promise((resolve) => setTimeout(resolve, 50));
  assert.equal(rows().length, 2, "a stale initial response must not overwrite newly created todos");

  await tabs.find((tab) => tab.dataset.filter === "false").dispatch("click");
  elements["#search-input"].value = "APPLE"; await elements["#search-input"].dispatch("input");
  await waitFor(() => rows().length === 1, "case-insensitive title search should filter the list");
  elements["#search-input"].value = ""; await elements["#search-input"].dispatch("input");
  await waitFor(() => rows().length === 2, "clearing search should restore both todos");
  elements["#sort-select"].value = "title"; await elements["#sort-select"].dispatch("change");
  assert.equal(rows()[0].children[1].textContent, "Apple task", "title sort should place Apple task before zebra task");

  rows()[0].children[0].checked = true; await rows()[0].children[0].dispatch("change");
  await waitFor(() => rows().length === 1, "completing a todo should refresh the incomplete filter");
  await tabs.find((tab) => tab.dataset.filter === "true").dispatch("click");
  await waitFor(() => rows().length === 1 && rows()[0].children[1].textContent === "Apple task", "completed filter should show the completed todo");
  await tabs.find((tab) => tab.dataset.filter === "all").dispatch("click");
  await waitFor(() => rows().length === 2, "all filter should show both todos");
  await button(rows()[0], "View todo details").dispatch("click");
  assert(elements["#notice"].textContent.includes("Apple task"));

  await button(rows()[0], "Edit title").dispatch("click");
  const editor = rows()[0].children.find((child) => child.classList.contains("edit-input"));
  editor.value = "Apple edited"; await editor.dispatch("keydown", { key: "Enter" });
  await waitFor(() => rows()[0].children[1].textContent.includes("edited"), "editing should refresh the displayed title");
  await button(rows()[0], "Delete todo").dispatch("click");
  await waitFor(() => rows().length === 1, "deleting a todo should refresh the list");

  const validEmojiTitle = "😀".repeat(101);
  elements["#new-title"].value = validEmojiTitle;
  await elements["#create-form"].dispatch("submit");
  await waitFor(() => rows().length === 2, "a title with 101 emoji should be accepted as 101 characters");
  const emojiRow = rows().find((row) => row.children[1].textContent === validEmojiTitle);
  assert(emojiRow, "the accepted emoji title should be displayed");
  await button(emojiRow, "Edit title").dispatch("click");
  let emojiEditor = rows().find((row) => row.children.some((child) => child.classList.contains("edit-input")))
    .children.find((child) => child.classList.contains("edit-input"));
  emojiEditor.value = "😀".repeat(200);
  await emojiEditor.dispatch("keydown", { key: "Enter" });
  await waitFor(() => rows().some((row) => row.children[1].textContent === "😀".repeat(200)), "an edit with 200 emoji should be accepted");
  const editedEmojiRow = rows().find((row) => row.children[1].textContent === "😀".repeat(200));
  await button(editedEmojiRow, "Edit title").dispatch("click");
  emojiEditor = rows().find((row) => row.children.some((child) => child.classList.contains("edit-input")))
    .children.find((child) => child.classList.contains("edit-input"));
  emojiEditor.value = "😀".repeat(201);
  await emojiEditor.dispatch("keydown", { key: "Enter" });
  assert(elements["#notice"].textContent.includes("between 1 and 200 characters"), "201 emoji should be rejected in edit validation");
  await emojiEditor.dispatch("keydown", { key: "Escape" });
  await waitFor(() => rows().some((row) => row.children[1].textContent === "😀".repeat(200)), "cancelling invalid edit should restore the saved title");
  const emojiTodo = rows().find((row) => row.children[1].textContent === "😀".repeat(200));
  await button(emojiTodo, "Delete todo").dispatch("click");
  await waitFor(() => rows().length === 1, "deleting the emoji todo should refresh the list");

  console.log("frontend/API integration passed");
})().catch((error) => { console.error(error); process.exitCode = 1; });
'''
        result = subprocess.run(
            [shutil.which("node"), "-e", harness, f"http://127.0.0.1:{server.server_port}"],
            input=app_script,
            text=True,
            capture_output=True,
            check=False,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        assert "frontend/API integration passed" in result.stdout
        assert sort_request_captured.wait(timeout=1), "frontend did not request title sorting from the API"
        assert client.get("/todos").json() == [{"id": 1, "title": "zebra task", "done": False}]
    finally:
        release_initial_list.set()
        server.shutdown()
        server.server_close()
        thread.join()
