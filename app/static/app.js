const form = document.querySelector("#create-form");
const titleInput = document.querySelector("#new-title");
const list = document.querySelector("#todo-list");
const count = document.querySelector("#todo-count");
const searchInput = document.querySelector("#search-input");
const sortSelect = document.querySelector("#sort-select");
const notice = document.querySelector("#notice");
const themeToggle = document.querySelector("#theme-toggle");
let activeFilter = "all";
let todos = [];
let searchTimer;
let loadGeneration = 0;

function setChristmasTheme(enabled) {
  document.body.dataset.theme = enabled ? "christmas" : "";
  themeToggle.setAttribute("aria-pressed", String(enabled));
  themeToggle.textContent = `🎄 Christmas theme: ${enabled ? "on" : "off"}`;
}

themeToggle?.addEventListener("click", () => {
  setChristmasTheme(themeToggle.getAttribute("aria-pressed") !== "true");
});

function showError(message) {
  notice.classList.remove("detail-notice");
  notice.textContent = message;
  notice.hidden = false;
}

function showDetail(message) {
  notice.classList.add("detail-notice");
  notice.textContent = message;
  notice.hidden = false;
}

function clearError() {
  notice.classList.remove("detail-notice");
  notice.textContent = "";
  notice.hidden = true;
}

async function request(url, options = {}) {
  const response = await fetch(url, options);
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const body = await response.json();
      message = Array.isArray(body.detail)
        ? body.detail.map((issue) => issue.msg).join("; ")
        : body.detail || message;
    } catch { /* Keep the HTTP status message when the response is not JSON. */ }
    throw new Error(message);
  }
  return response.status === 204 ? null : response.json();
}

function addActionButton(label, symbol, className, action) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = `icon-button ${className || ""}`;
  button.setAttribute("aria-label", label);
  button.title = label;
  button.textContent = symbol;
  button.addEventListener("click", action);
  return button;
}

function render() {
  list.replaceChildren();
  count.textContent = String(todos.length);
  if (!todos.length) {
    const empty = document.createElement("div");
    empty.className = "empty-state";
    const icon = document.createElement("span");
    icon.className = "empty-icon";
    icon.setAttribute("aria-hidden", "true");
    icon.textContent = "✳";
    const title = document.createElement("strong");
    title.textContent = searchInput.value || activeFilter !== "all" ? "No matching todos" : "A fresh page";
    const copy = document.createElement("p");
    copy.textContent = searchInput.value || activeFilter !== "all" ? "Try changing your filters or search." : "Add a task above and make today count.";
    empty.append(icon, title, copy);
    list.append(empty);
    return;
  }

  for (const todo of todos) {
    const row = document.createElement("article");
    row.className = `todo-item${todo.done ? " is-done" : ""}`;

    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.className = "todo-check";
    checkbox.checked = todo.done;
    checkbox.setAttribute("aria-label", `Mark ${todo.title} ${todo.done ? "incomplete" : "complete"}`);
    checkbox.addEventListener("change", () => updateTodo(todo.id, { done: checkbox.checked }));

    const title = document.createElement("span");
    title.className = "todo-title";
    title.textContent = todo.title;
    const id = document.createElement("span");
    id.className = "todo-id";
    id.textContent = `#${todo.id}`;
    const actions = document.createElement("div");
    actions.className = "item-actions";
    actions.append(
      addActionButton("View todo details", "↗", "", () => viewTodo(todo.id)),
      addActionButton("Edit title", "✎", "", () => beginEdit(row, todo)),
      addActionButton("Delete todo", "×", "delete", () => deleteTodo(todo.id)),
    );
    row.append(checkbox, title, id, actions);
    list.append(row);
  }
}

function compareTitles(left, right) {
  return left.title.localeCompare(right.title, undefined, { sensitivity: "base" });
}

async function loadTodos({ preserveError = false } = {}) {
  const generation = ++loadGeneration;
  const params = new URLSearchParams();
  if (activeFilter !== "all") params.set("done", activeFilter);
  const search = searchInput.value.trim();
  if (search) params.set("search", search);
  if (sortSelect.value === "title") params.set("sort_by", "title");
  list.setAttribute("aria-busy", "true");
  try {
    const query = params.toString();
    const result = await request(`/todos${query ? `?${query}` : ""}`);
    // A slower earlier request must not replace a newer list (for example, the
    // initial load completing after a create has already triggered a refresh).
    if (generation !== loadGeneration) return;
    // Apply the selected ordering locally as well as requesting server sorting,
    // so the visible order stays reliable if an intermediary returns insertion order.
    todos = sortSelect.value === "title" ? [...result].sort(compareTitles) : result;
    if (!preserveError) clearError();
    render();
  } catch (error) {
    if (generation === loadGeneration) showError(`Could not load todos: ${error.message}`);
  } finally {
    if (generation === loadGeneration) list.setAttribute("aria-busy", "false");
  }
}

async function updateTodo(id, fields) {
  try {
    await request(`/todos/${id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(fields) });
    clearError();
    await loadTodos();
  } catch (error) {
    showError(`Could not update todo: ${error.message}`);
    await loadTodos({ preserveError: true });
  }
}

async function deleteTodo(id) {
  try {
    await request(`/todos/${id}`, { method: "DELETE" });
    clearError();
    await loadTodos();
  } catch (error) {
    showError(`Could not delete todo: ${error.message}`);
  }
}

async function viewTodo(id) {
  try {
    const todo = await request(`/todos/${id}`);
    showDetail(`Todo #${todo.id}: ${todo.title} — ${todo.done ? "completed" : "not completed"}`);
  } catch (error) {
    showError(`Could not retrieve todo: ${error.message}`);
  }
}

function beginEdit(row, todo) {
  const title = row.querySelector(".todo-title");
  const input = document.createElement("input");
  input.className = "edit-input";
  input.value = todo.title;
  input.minLength = 1;
  input.setAttribute("aria-label", `Edit title for todo ${todo.id}`);
  title.replaceWith(input);
  input.focus();
  input.select();
  const save = async () => {
    const nextTitle = input.value.trim();
    if (!nextTitle || [...nextTitle].length > 200) {
      showError("Todo titles must be between 1 and 200 characters.");
      input.focus();
      return;
    }
    if (nextTitle === todo.title) return loadTodos();
    await updateTodo(todo.id, { title: nextTitle });
  };
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter") save();
    if (event.key === "Escape") loadTodos();
  });
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const title = titleInput.value.trim();
  if (!title || [...title].length > 200) {
    showError("Please enter a todo title between 1 and 200 characters.");
    titleInput.focus();
    return;
  }
  try {
    await request("/todos", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ title }) });
    titleInput.value = "";
    clearError();
    if (activeFilter === "true") activeFilter = "all";
    document.querySelectorAll(".filter-tab").forEach((tab) => {
      const selected = tab.dataset.filter === activeFilter;
      tab.classList.toggle("active", selected);
      tab.setAttribute("aria-pressed", String(selected));
    });
    await loadTodos();
    titleInput.focus();
  } catch (error) {
    showError(`Could not create todo: ${error.message}`);
  }
});

document.querySelectorAll(".filter-tab").forEach((tab) => tab.addEventListener("click", () => {
  activeFilter = tab.dataset.filter;
  document.querySelectorAll(".filter-tab").forEach((item) => {
    const selected = item === tab;
    item.classList.toggle("active", selected);
    item.setAttribute("aria-pressed", String(selected));
  });
  loadTodos();
}));
searchInput.addEventListener("input", () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(loadTodos, 180);
});
sortSelect.addEventListener("change", () => {
  clearTimeout(searchTimer);
  if (sortSelect.value === "title") {
    todos = [...todos].sort(compareTitles);
    render();
  }
  return loadTodos();
});
loadTodos();
