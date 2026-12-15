"""A small in-memory todo API used as the playground for the agent team."""

from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, status
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StrictBool, model_validator

app = FastAPI(title="Todo API", version="0.1.0")


class TodoIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class TodoUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    done: StrictBool | None = None

    @model_validator(mode="after")
    def require_update_field(self) -> "TodoUpdate":
        fields_set = self.model_fields_set
        if not fields_set:
            raise ValueError("At least one field must be provided")
        if "title" in fields_set and self.title is None:
            raise ValueError("title must not be null")
        if "done" in fields_set and self.done is None:
            raise ValueError("done must not be null")
        return self


class Todo(BaseModel):
    id: int
    title: str
    done: bool = False


_todos: dict[int, Todo] = {}
_next_id = 1


def reset() -> None:
    """Clear all todos. Used by the tests."""
    global _next_id
    _todos.clear()
    _next_id = 1


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/todos")
def list_todos(
    done: bool | None = None,
    search: str | None = Query(default=None, min_length=1),
    sort_by: Literal["title"] | None = None,
) -> list[Todo]:
    todos = list(_todos.values())
    if done is not None:
        todos = [todo for todo in todos if todo.done is done]
    if search is not None:
        search_term = search.casefold()
        todos = [todo for todo in todos if search_term in todo.title.casefold()]
    if sort_by == "title":
        todos.sort(key=lambda todo: todo.title)
    return todos


@app.get("/todos/count")
def count_incomplete_todos() -> dict[str, int]:
    return {"count": sum(todo.done is False for todo in _todos.values())}


@app.post("/todos", status_code=status.HTTP_201_CREATED)
def create_todo(body: TodoIn) -> Todo:
    global _next_id
    todo = Todo(id=_next_id, title=body.title)
    _todos[todo.id] = todo
    _next_id += 1
    return todo


@app.get("/todos/{todo_id}")
def get_todo(todo_id: int) -> Todo:
    if todo_id not in _todos:
        raise HTTPException(status_code=404, detail="Todo not found")
    return _todos[todo_id]


@app.patch("/todos/{todo_id}")
def update_todo(todo_id: int, body: TodoUpdate) -> Todo:
    if todo_id not in _todos:
        raise HTTPException(status_code=404, detail="Todo not found")
    todo = _todos[todo_id].model_copy(update=body.model_dump(exclude_unset=True))
    _todos[todo_id] = todo
    return todo


@app.delete("/todos/{todo_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_todo(todo_id: int) -> None:
    if _todos.pop(todo_id, None) is None:
        raise HTTPException(status_code=404, detail="Todo not found")


_STATIC_DIR = Path(__file__).parent / "static"


@app.get("/", include_in_schema=False)
def frontend() -> FileResponse:
    return FileResponse(_STATIC_DIR / "index.html")


app.mount("/static", StaticFiles(directory=_STATIC_DIR), name="static")
