import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import todo


class TodoStorageTests(unittest.TestCase):
    def test_deeply_nested_json_is_store_error(self):
        self.path.write_text("[" * 10000 + "]" * 10000, encoding="utf-8")

        with self.assertRaises(todo.TodoStoreError):
            todo.load_data(self.path)

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.path = Path(self.temp_dir.name) / "todos.json"

    def write_data(self, data):
        self.path.write_text(json.dumps(data), encoding="utf-8")

    def test_load_missing_file_is_empty(self):
        self.assertEqual(todo.load_data(self.path), todo.TodoData(1, 1, []))

    def test_add_persists_todo_and_allocates_unique_ids(self):
        first = todo.add_todo(self.path, "  buy milk  ")
        second = todo.add_todo(self.path, "write tests")

        self.assertEqual(first, todo.Todo(1, "buy milk", False))
        self.assertEqual(second, todo.Todo(2, "write tests", False))
        self.assertEqual(todo.list_todos(self.path), [first, second])
        self.assertEqual(todo.load_data(self.path).next_id, 3)

    def test_add_rejects_blank_text_without_writing(self):
        with self.assertRaises(todo.TodoInputError):
            todo.add_todo(self.path, " \t\n ")
        self.assertFalse(self.path.exists())

    def test_invalid_store_fails_without_overwriting(self):
        valid = {
            "version": 1,
            "next_id": 3,
            "todos": [
                {"id": 1, "text": "first", "completed": False},
                {"id": 2, "text": "second", "completed": True},
            ],
        }
        invalid_documents = [
            {**valid, "extra": True},
            {"version": 1, "next_id": 3},
            {**valid, "version": 2},
            {**valid, "version": True},
            {**valid, "next_id": True},
            {**valid, "next_id": 2},
            {**valid, "todos": [{**valid["todos"][0], "extra": "no"}]},
            {**valid, "todos": [{**valid["todos"][0], "id": True}]},
            {**valid, "todos": [{**valid["todos"][0], "text": "  "}]},
            {**valid, "todos": [{**valid["todos"][0], "completed": 1}]},
            {
                **valid,
                "todos": [valid["todos"][0], valid["todos"][0]],
            },
            {
                **valid,
                "todos": [valid["todos"][1], valid["todos"][0]],
            },
            {**valid, "todos": "not a list"},
        ]
        for document in invalid_documents:
            with self.subTest(document=document):
                self.write_data(document)
                before = self.path.read_bytes()
                with self.assertRaises(todo.TodoStoreError):
                    todo.load_data(self.path)
                self.assertEqual(self.path.read_bytes(), before)

        self.path.write_text("{malformed json", encoding="utf-8")
        before = self.path.read_bytes()
        with self.assertRaises(todo.TodoStoreError):
            todo.load_data(self.path)
        self.assertEqual(self.path.read_bytes(), before)

    def test_complete_marks_existing_only_and_repeat_is_idempotent(self):
        added = todo.add_todo(self.path, "finish")

        completed = todo.complete_todo(self.path, added.id)
        completed_again = todo.complete_todo(self.path, added.id)

        self.assertEqual(completed, todo.Todo(added.id, added.text, True))
        self.assertEqual(completed_again, completed)
        self.assertEqual(todo.list_todos(self.path), [completed])
        with self.assertRaises(todo.TodoNotFoundError):
            todo.complete_todo(self.path, 10)
        self.assertEqual(todo.list_todos(self.path), [completed])

    def test_delete_existing_and_unknown_id(self):
        added = todo.add_todo(self.path, "remove")

        self.assertEqual(todo.delete_todo(self.path, added.id), added)
        before = self.path.read_bytes()
        with self.assertRaises(todo.TodoNotFoundError):
            todo.delete_todo(self.path, added.id)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(todo.list_todos(self.path), [])

    def test_deleted_ids_are_not_reused(self):
        first = todo.add_todo(self.path, "first")
        todo.add_todo(self.path, "second")
        todo.delete_todo(self.path, first.id)

        third = todo.add_todo(self.path, "third")

        self.assertEqual(third.id, 3)
        self.assertEqual(todo.load_data(self.path).next_id, 4)

    def test_save_failure_preserves_existing_file(self):
        self.path.write_bytes(b"existing valid content")
        before = self.path.read_bytes()
        data = todo.TodoData(1, 2, [todo.Todo(1, "new", False)])

        with mock.patch("todo.os.replace", side_effect=OSError("replace failed")):
            with self.assertRaises(todo.TodoStoreError):
                todo.save_data(self.path, data)

        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(list(Path(self.temp_dir.name).iterdir()), [self.path])

    def test_data_path_default_and_override(self):
        with mock.patch.dict(os.environ, {}, clear=True), mock.patch(
            "todo.Path.home", return_value=Path(self.temp_dir.name)
        ):
            self.assertEqual(
                todo.default_data_path(),
                Path(self.temp_dir.name) / ".todo-cli.json",
            )
        with mock.patch.dict(os.environ, {"TODO_CLI_DATA": "~/custom.json"}):
            self.assertEqual(
                todo.default_data_path(),
                Path.home() / "custom.json",
            )


    def test_large_integer_in_store_is_reported_as_store_error(self):
        self.path.write_text(
            '{"version":1,"next_id":' + ("9" * 5000) + ',"todos":[]}',
            encoding="utf-8",
        )

        with self.assertRaises(todo.TodoStoreError):
            todo.load_data(self.path)

    def test_duplicate_json_keys_are_rejected(self):
        invalid_documents = (
            '{"version":1,"version":1,"next_id":1,"todos":[]}',
            '{"version":1,"next_id":2,"todos":['
            '{"id":1,"text":"first","text":"last","completed":false}]}',
        )

        for document in invalid_documents:
            with self.subTest(document=document):
                self.path.write_text(document, encoding="utf-8")
                with self.assertRaises(todo.TodoStoreError):
                    todo.load_data(self.path)

    def test_mutation_apis_reject_invalid_ids_without_writing(self):
        todo.add_todo(self.path, "first")
        original = self.path.read_bytes()

        for operation in (todo.complete_todo, todo.delete_todo):
            for invalid_id in (True, 1.0, 0, -1, "1", None):
                with self.subTest(operation=operation.__name__, todo_id=invalid_id):
                    with self.assertRaises(todo.TodoInputError):
                        operation(self.path, invalid_id)
                    self.assertEqual(self.path.read_bytes(), original)

    def test_mutation_waits_for_interprocess_lock(self):
        code = (
            "import sys; from pathlib import Path; import todo; "
            "todo.add_todo(Path(sys.argv[1]), 'child')"
        )

        with todo._mutation_lock(self.path):
            process = subprocess.Popen(
                [sys.executable, "-c", code, str(self.path)],
                cwd=Path(__file__).resolve().parent,
            )
            with self.assertRaises(subprocess.TimeoutExpired):
                process.wait(timeout=0.2)

        self.assertEqual(process.wait(timeout=5), 0)
        self.assertEqual([item.text for item in todo.list_todos(self.path)], ["child"])


class TodoCliTests(unittest.TestCase):
    def test_main_reports_deeply_nested_json_store_error(self):
        self.path.write_text("[" * 10000 + "]" * 10000, encoding="utf-8")

        result, stdout, stderr = self.run_main(["list"])

        self.assertEqual(result, 1)
        self.assertEqual(stdout, "")
        self.assertTrue(stderr.startswith("error: "))

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.path = Path(self.temp_dir.name) / "todos.json"
        self.env = mock.patch.dict(
            os.environ, {"TODO_CLI_DATA": str(self.path)}
        )
        self.env.start()
        self.addCleanup(self.env.stop)

    def run_main(self, args):
        stdout = io.StringIO()
        stderr = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            result = todo.main(args)
        return result, stdout.getvalue(), stderr.getvalue()

    def test_main_reports_large_integer_store_error(self):
        self.path.write_text(
            '{"version":1,"next_id":' + ("9" * 5000) + ',"todos":[]}',
            encoding="utf-8",
        )

        result, stdout, stderr = self.run_main(["list"])

        self.assertEqual(result, 1)
        self.assertEqual(stdout, "")
        self.assertTrue(stderr.startswith("error: "))

    def test_main_add_persists_between_calls(self):
        result, output, error = self.run_main(["add", "water plants"])
        self.assertEqual((result, output, error), (0, "Added #1: water plants\n", ""))

        result, output, error = self.run_main(["list"])
        self.assertEqual((result, output, error), (0, "#1 [ ] water plants\n", ""))

    def test_main_list_shows_empty_and_item_status(self):
        self.assertEqual(
            self.run_main(["list"]),
            (0, "No todos.\n", ""),
        )
        todo.add_todo(self.path, "open")
        todo.add_todo(self.path, "done")
        todo.complete_todo(self.path, 2)

        self.assertEqual(
            self.run_main(["list"]),
            (0, "#1 [ ] open\n#2 [x] done\n", ""),
        )

    def test_main_delete_and_missing_id(self):
        todo.add_todo(self.path, "remove")

        self.assertEqual(
            self.run_main(["delete", "1"]),
            (0, "Deleted #1: remove\n", ""),
        )
        result, output, error = self.run_main(["delete", "1"])
        self.assertEqual(result, 2)
        self.assertEqual(output, "")
        self.assertIn("error: ", error)

    def test_main_missing_id_returns_error_without_mutation(self):
        todo.add_todo(self.path, "keep")
        before = self.path.read_bytes()

        result, output, error = self.run_main(["complete", "8"])

        self.assertEqual(result, 2)
        self.assertEqual(output, "")
        self.assertIn("error: ", error)
        self.assertEqual(self.path.read_bytes(), before)

    def test_main_command_outputs_and_exit_codes(self):
        self.assertEqual(
            self.run_main(["add", "item"]),
            (0, "Added #1: item\n", ""),
        )
        self.assertEqual(
            self.run_main(["complete", "1"]),
            (0, "Completed #1: item\n", ""),
        )
        result, output, error = self.run_main(["add", "  "])
        self.assertEqual(result, 2)
        self.assertEqual(output, "")
        self.assertTrue(error.startswith("error: "))

        self.path.write_text("{invalid", encoding="utf-8")
        result, output, error = self.run_main(["list"])
        self.assertEqual(result, 1)
        self.assertEqual(output, "")
        self.assertTrue(error.startswith("error: "))

    def test_main_help_does_not_access_storage(self):
        with self.assertRaises(SystemExit) as raised:
            self.run_main(["--help"])

        self.assertEqual(raised.exception.code, 0)
        self.assertFalse(self.path.exists())

    def test_main_empty_data_override_returns_error(self):
        with mock.patch.dict(os.environ, {"TODO_CLI_DATA": ""}):
            result, output, error = self.run_main(["list"])

        self.assertEqual(result, 2)
        self.assertEqual(output, "")
        self.assertTrue(error.startswith("error: "))
        self.assertFalse(self.path.exists())

    def test_main_argparse_usage_errors_exit_two(self):
        for args in (["unknown"], ["complete", "0"], ["complete", "nope"]):
            with self.subTest(args=args), self.assertRaises(SystemExit) as raised:
                self.run_main(args)
            self.assertEqual(raised.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
