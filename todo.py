import argparse
import json
import os
import sys
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator, Optional, Sequence

if os.name == "nt":
    import msvcrt
else:
    import fcntl


class TodoInputError(Exception):
    """Raised when a user-provided value is invalid."""


class TodoNotFoundError(Exception):
    """Raised when an operation references an unknown todo ID."""


class TodoStoreError(Exception):
    """Raised when todo data cannot be read, validated, or written."""


@dataclass
class Todo:
    id: int
    text: str
    completed: bool


@dataclass
class TodoData:
    version: int
    next_id: int
    todos: list[Todo]


def default_data_path() -> Path:
    override = os.environ.get("TODO_CLI_DATA")
    if override is not None:
        if not override:
            raise TodoInputError("TODO_CLI_DATA must not be empty")
        return Path(override).expanduser()
    return Path.home() / ".todo-cli.json"


def _validate_data(data: TodoData) -> None:
    if not isinstance(data, TodoData):
        raise TodoStoreError("todo data has an invalid shape")
    if type(data.version) is not int or data.version != 1:
        raise TodoStoreError("unsupported todo data version")
    if type(data.next_id) is not int or data.next_id < 1:
        raise TodoStoreError("next_id must be a positive integer")
    if not isinstance(data.todos, list):
        raise TodoStoreError("todos must be a list")

    previous_id = 0
    for item in data.todos:
        if not isinstance(item, Todo):
            raise TodoStoreError("todo item has an invalid shape")
        if type(item.id) is not int or item.id <= previous_id:
            raise TodoStoreError("todo IDs must be positive and in ascending order")
        if not isinstance(item.text, str) or not item.text.strip():
            raise TodoStoreError("todo text must be a nonblank string")
        if type(item.completed) is not bool:
            raise TodoStoreError("todo completed value must be a boolean")
        previous_id = item.id

    if data.next_id <= previous_id:
        raise TodoStoreError("next_id must exceed every existing todo ID")


def _decode_data(value: object) -> TodoData:
    if not isinstance(value, dict) or set(value) != {"version", "next_id", "todos"}:
        raise TodoStoreError("todo data must contain exactly version, next_id, and todos")

    raw_todos = value["todos"]
    if not isinstance(raw_todos, list):
        raise TodoStoreError("todos must be a list")

    todos = []
    for raw_item in raw_todos:
        if not isinstance(raw_item, dict) or set(raw_item) != {
            "id",
            "text",
            "completed",
        }:
            raise TodoStoreError("each todo must contain exactly id, text, and completed")
        todos.append(
            Todo(
                id=raw_item["id"],
                text=raw_item["text"],
                completed=raw_item["completed"],
            )
        )

    data = TodoData(
        version=value["version"],
        next_id=value["next_id"],
        todos=todos,
    )
    _validate_data(data)
    return data


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate object key: {key}")
        result[key] = value
    return result


@contextmanager
def _mutation_lock(path: Path) -> Iterator[None]:
    lock_path = path.with_name(path.name + ".lock")
    try:
        lock_file = lock_path.open("a+b")
    except OSError as error:
        raise TodoStoreError(f"cannot lock todo data: {error}") from error

    try:
        if os.name == "nt":
            lock_file.seek(0, os.SEEK_END)
            if lock_file.tell() == 0:
                lock_file.write(b"\0")
                lock_file.flush()
            lock_file.seek(0)
            msvcrt.locking(lock_file.fileno(), msvcrt.LK_LOCK, 1)
        else:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
    except OSError as error:
        lock_file.close()
        raise TodoStoreError(f"cannot lock todo data: {error}") from error

    try:
        yield
    finally:
        try:
            if os.name == "nt":
                lock_file.seek(0)
                msvcrt.locking(lock_file.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
        except OSError as error:
            raise TodoStoreError(f"cannot unlock todo data: {error}") from error
        finally:
            lock_file.close()


def load_data(path: Path) -> TodoData:
    try:
        contents = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return TodoData(version=1, next_id=1, todos=[])
    except (OSError, UnicodeError) as error:
        raise TodoStoreError(f"cannot read todo data: {error}") from error

    try:
        value = json.loads(contents, object_pairs_hook=_unique_object)
    except (ValueError, UnicodeError, RecursionError) as error:
        raise TodoStoreError(f"invalid todo data: {error}") from error
    return _decode_data(value)


def save_data(path: Path, data: TodoData) -> None:
    _validate_data(data)
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)
            json.dump(
                {
                    "version": data.version,
                    "next_id": data.next_id,
                    "todos": [
                        {
                            "id": item.id,
                            "text": item.text,
                            "completed": item.completed,
                        }
                        for item in data.todos
                    ],
                },
                temporary_file,
                ensure_ascii=False,
            )
            temporary_file.write("\n")
        os.replace(temporary_path, path)
    except (OSError, TypeError, ValueError) as error:
        if temporary_path is not None:
            try:
                temporary_path.unlink()
            except FileNotFoundError:
                pass
            except OSError:
                pass
        raise TodoStoreError(f"cannot save todo data: {error}") from error


def add_todo(path: Path, text: str) -> Todo:
    if not isinstance(text, str) or not text.strip():
        raise TodoInputError("todo text must not be blank")
    with _mutation_lock(path):
        data = load_data(path)
        item = Todo(id=data.next_id, text=text.strip(), completed=False)
        data.todos.append(item)
        data.next_id += 1
        save_data(path, data)
    return item


def list_todos(path: Path) -> list[Todo]:
    return load_data(path).todos


def complete_todo(path: Path, todo_id: int) -> Todo:
    _validate_todo_id(todo_id)
    with _mutation_lock(path):
        data = load_data(path)
        for item in data.todos:
            if item.id == todo_id:
                if not item.completed:
                    item.completed = True
                    save_data(path, data)
                return item
        raise TodoNotFoundError(f"todo #{todo_id} was not found")


def delete_todo(path: Path, todo_id: int) -> Todo:
    _validate_todo_id(todo_id)
    with _mutation_lock(path):
        data = load_data(path)
        for index, item in enumerate(data.todos):
            if item.id == todo_id:
                del data.todos[index]
                save_data(path, data)
                return item
        raise TodoNotFoundError(f"todo #{todo_id} was not found")


def _validate_todo_id(todo_id: int) -> None:
    if type(todo_id) is not int or todo_id <= 0:
        raise TodoInputError("todo ID must be a positive integer")


def _positive_int(value: str) -> int:
    try:
        parsed = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("ID must be a positive integer") from error
    if parsed <= 0:
        raise argparse.ArgumentTypeError("ID must be a positive integer")
    return parsed


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Manage a small todo list.")
    commands = parser.add_subparsers(dest="command", required=True)

    add_parser = commands.add_parser("add", help="add a todo")
    add_parser.add_argument("text", help="todo text")
    commands.add_parser("list", help="list all todos")

    complete_parser = commands.add_parser("complete", help="complete a todo")
    complete_parser.add_argument("id", type=_positive_int, metavar="ID")

    delete_parser = commands.add_parser("delete", help="delete a todo")
    delete_parser.add_argument("id", type=_positive_int, metavar="ID")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        path = default_data_path()
        if args.command == "add":
            item = add_todo(path, args.text)
            print(f"Added #{item.id}: {item.text}")
        elif args.command == "list":
            items = list_todos(path)
            if not items:
                print("No todos.")
            else:
                for item in items:
                    status = "x" if item.completed else " "
                    print(f"#{item.id} [{status}] {item.text}")
        elif args.command == "complete":
            item = complete_todo(path, args.id)
            print(f"Completed #{item.id}: {item.text}")
        else:
            item = delete_todo(path, args.id)
            print(f"Deleted #{item.id}: {item.text}")
    except (TodoInputError, TodoNotFoundError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    except TodoStoreError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
