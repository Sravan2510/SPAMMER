
import tempfile
import unittest
from pathlib import Path

from project_analyzer import (
    scan_project,
    read_project_file,
    analyze_python_imports,
    classify_project_dependencies,
    build_dependency_map,
    build_project_context,
    find_relevant_project_files,
)

class TestProjectAnalyzer(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.project_path = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def create_file(self, relative_path, content="test content"):
        file_path = self.project_path / relative_path
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(content, encoding="utf-8")
        return file_path

    def test_scan_supported_files(self):
        self.create_file("main.py")
        self.create_file("README.md")
        self.create_file("notes.txt")

        files = scan_project(self.project_path)

        self.assertEqual(
            files,
            ["README.md", "main.py", "notes.txt"]
        )

    def test_scan_ignores_restricted_files(self):
        self.create_file("main.py")
        self.create_file("main_backup.py")
        self.create_file("data.db")
        self.create_file(".env")
        self.create_file("__pycache__/cache.py")

        files = scan_project(self.project_path)

        self.assertEqual(files, ["main.py"])

    def test_read_supported_file(self):
        self.create_file("README.md", "Hello SPAMMER")

        content = read_project_file(
            "README.md",
            self.project_path
        )

        self.assertEqual(content, "Hello SPAMMER")

    def test_block_database(self):
        self.create_file("data.db")

        with self.assertRaises(ValueError):
            read_project_file("data.db", self.project_path)

    def test_block_backup_file(self):
        self.create_file("main_backup.py")

        with self.assertRaises(ValueError):
            read_project_file("main_backup.py", self.project_path)

    def test_block_outside_project(self):
        with self.assertRaises(ValueError):
            read_project_file(
                "../../outside.txt",
                self.project_path
            )

    def test_block_unsupported_file(self):
        self.create_file("image.png")

        with self.assertRaises(ValueError):
            read_project_file("image.png", self.project_path)

    def test_block_oversized_file(self):
        self.create_file("large.txt", "A" * (1024 * 1024 + 1))

        with self.assertRaises(ValueError):
            read_project_file("large.txt", self.project_path)


    def test_block_symbolic_link(self):
        outside_file = self.project_path.parent / "outside_test.txt"
        outside_file.write_text(
            "This file is outside the project.",
            encoding="utf-8"
        )

        try:
            link_path = self.project_path / "linked.txt"
            link_path.symlink_to(outside_file)

            with self.assertRaises(ValueError):
                read_project_file(
                    "linked.txt",
                    self.project_path
                )
        finally:
            if outside_file.exists():
                outside_file.unlink()


    def test_analyze_ordinary_imports(self):
        self.create_file(
            "main.py",
            "import os\nimport json\n"
        )

        results = analyze_python_imports(self.project_path)

        self.assertEqual(
            results["main.py"],
            ["json", "os"]
        )

    def test_analyze_multiple_imports(self):
        self.create_file(
            "main.py",
            "import os, json\nfrom pathlib import Path\n"
        )

        results = analyze_python_imports(self.project_path)

        self.assertEqual(
            results["main.py"],
            ["json", "os", "pathlib"]
        )

    def test_analyze_relative_imports(self):
        self.create_file(
            "main.py",
            "from . import memory\n"
            "from ..utils import helper\n"
        )

        results = analyze_python_imports(self.project_path)

        self.assertEqual(
            results["main.py"],
            [".", "..utils"]
        )

    def test_reject_invalid_python_syntax(self):
        self.create_file(
            "broken.py",
            "def broken_function(\n"
        )

        with self.assertRaises(ValueError):
            analyze_python_imports(self.project_path)
    def test_classify_project_dependencies(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project = Path(temp_dir)

            (project / "main.py").write_text(
                "import os\n"
                "import json\n"
                "import memory\n"
                "import ollama\n"
            )

            (project / "memory.py").write_text(
                "import sqlite3\n"
            )

            result = classify_project_dependencies(project)

            self.assertEqual(
                result["main.py"]["internal"],
                ["memory"]
            )

            self.assertEqual(
                result["main.py"]["standard_library"],
                ["json", "os"]
            )

            self.assertEqual(
                result["main.py"]["third_party"],
                ["ollama"]
            )

            self.assertEqual(
                result["memory.py"]["standard_library"],
                ["sqlite3"]
            )

    def test_classify_relative_imports(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project = Path(temp_dir)

            (project / "main.py").write_text(
                "from . import memory\n"
            )

            result = classify_project_dependencies(project)

            self.assertEqual(
                result["main.py"]["internal"],
                ["."]
            )
    def test_build_dependency_map(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project = Path(temp_dir)

            (project / "main.py").write_text(
                "import memory\n"
                "import ollama\n"
                "import os\n"
            )

            (project / "memory.py").write_text(
                "import sqlite3\n"
            )

            result = build_dependency_map(project)

            self.assertEqual(
                result["main.py"],
                ["memory.py"]
            )

            self.assertEqual(
                result["memory.py"],
                []
            )
    def test_build_project_context(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project = Path(temp_dir)

            (project / "main.py").write_text(
                "print('Hello SPAMMER')"
            )

            (project / "README.md").write_text(
                "# Test Project"
            )

            context = build_project_context(project)

            self.assertIn("FILE: main.py", context)
            self.assertIn("print('Hello SPAMMER')", context)

            self.assertIn("FILE: README.md", context)
            self.assertIn("# Test Project", context)

    def test_find_relevant_project_files(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project = Path(temp_dir)

            (project / "memory.py").write_text(
                "def save_memory():\n"
                "    pass\n"
            )

            (project / "main.py").write_text(
                "def start_chat():\n"
                "    pass\n"
            )

            (project / "README.md").write_text(
                "# Project documentation"
            )

            results = find_relevant_project_files(
                "memory storage",
                project
            )

            self.assertTrue(results)

            self.assertEqual(
                results[0][0],
                "memory.py"
            )

            self.assertGreater(
                results[0][1],
                0
            )

if __name__ == "__main__":
    unittest.main()
