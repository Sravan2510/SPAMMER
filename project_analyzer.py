import ast
import sys
from pathlib import Path

# Supported project files
SUPPORTED_EXTENSIONS = {
    ".py",
    ".md",
    ".txt",
    ".json",
    ".yaml",
    ".yml",
    ".toml",
    ".ini",
    ".cfg",
    ".html",
    ".css",
    ".js",
    ".ts",
    ".java",
    ".c",
    ".cpp",
    ".h",
    ".sql",
    ".sh",
}

# Directories that should never be scanned
IGNORED_DIRECTORIES = {
    ".git",
    ".idea",
    ".venv",
    "venv",
    "env",
    "__pycache__",
    "node_modules",
    "dist",
    "build",
}

# Files that should never be scanned
IGNORED_FILES = {
    ".env",
    ".DS_Store",
}

# File patterns that should never be scanned
IGNORED_PATTERNS = {
    "*.pyc",
    "*.db",
    "*.sqlite",
    "*.sqlite3",
    "*_backup.py",
}


def scan_project(project_path=None):
    """
    Discover supported files inside a project directory.

    This function only reads directory and file metadata.
    It does not open, modify, or execute project files.
    """

    if project_path is None:
        project_path = Path(__file__).resolve().parent

    root = Path(project_path).expanduser().resolve()

    if not root.exists():
        raise FileNotFoundError(
            f"Project directory does not exist: {root}"
        )

    if not root.is_dir():
        raise NotADirectoryError(
            f"Project path is not a directory: {root}"
        )

    discovered_files = []

    for file_path in root.rglob("*"):

        if not file_path.is_file():
            continue

        relative_path = file_path.relative_to(root)
        parts = relative_path.parts

        # Skip ignored directories
        if any(
                part in IGNORED_DIRECTORIES
                for part in parts[:-1]
        ):
            continue

        # Skip hidden files and directories
        if any(
                part.startswith(".")
                for part in parts
        ):
            continue

        # Skip explicitly ignored files
        if file_path.name in IGNORED_FILES:
            continue

        # Skip ignored file patterns
        if any(
                file_path.match(pattern)
                for pattern in IGNORED_PATTERNS
        ):
            continue

        # Include only supported file extensions
        if file_path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            continue

        discovered_files.append(
            relative_path.as_posix()
        )

    return sorted(discovered_files)


# Maximum file size allowed for reading (1 MB)
MAX_FILE_SIZE = 1 * 1024 * 1024


def read_project_file(file_path, project_path=None):
    """
    Safely read a supported text file from the project.

    Only reads files. Never modifies or executes them.
    """

    if project_path is None:
        project_path = Path(__file__).resolve().parent

    root = Path(project_path).expanduser().resolve()

    if not root.exists() or not root.is_dir():
        raise NotADirectoryError(
            f"Invalid project directory: {root}"
        )

    requested_path = Path(file_path)

    if requested_path.is_absolute():
        raise ValueError(
            "Absolute file paths are not allowed."
        )

        # Reject symbolic links in the requested path
    current_path = root

    for part in requested_path.parts:
        if part in ("..", "."):
            continue

        current_path = current_path / part

        if current_path.is_symlink():
            raise ValueError(
                "Symbolic links cannot be read."
            )

    target = (root / requested_path).resolve()

    # Prevent access outside the project directory
    try:
        target.relative_to(root)
    except ValueError:
        raise ValueError(
            "Access outside the project directory is not allowed."
        )

    if not target.is_file():
        raise FileNotFoundError(
            f"Project file not found: {file_path}"
        )

    relative_path = target.relative_to(root)
    parts = relative_path.parts

    # Reject hidden files and ignored directories
    if any(part.startswith(".") for part in parts):
        raise ValueError("Hidden files cannot be read.")

    if any(
            part in IGNORED_DIRECTORIES
            for part in parts[:-1]
    ):
        raise ValueError("This directory is excluded from reading.")

    if target.name in IGNORED_FILES:
        raise ValueError("This file is excluded from reading.")

    if any(
            target.match(pattern)
            for pattern in IGNORED_PATTERNS
    ):
        raise ValueError("This file is excluded from reading.")

    if target.suffix.lower() not in SUPPORTED_EXTENSIONS:
        raise ValueError("Unsupported file type.")

    if target.stat().st_size > MAX_FILE_SIZE:
        raise ValueError(
            "File is too large. Maximum allowed size is 1 MB."
        )

    try:
        return target.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise ValueError(
            "File is not valid UTF-8 text and cannot be read."
        )

def analyze_python_imports(project_path=None):
    """
    Analyze Python import statements across the project.

    Uses Python AST parsing without executing project code.

    Returns:
        Dictionary mapping Python filenames to their imports.
    """

    if project_path is None:
        project_path = Path(__file__).resolve().parent

    python_files = [
        file_path
        for file_path in scan_project(project_path)
        if file_path.endswith(".py")
    ]

    import_map = {}

    for file_path in python_files:

        source_code = read_project_file(
            file_path,
            project_path
        )

        try:
            syntax_tree = ast.parse(source_code)

        except SyntaxError as error:
            raise ValueError(
                f"Cannot analyze {file_path}: {error}"
            ) from error

        imports = set()

        for node in ast.walk(syntax_tree):

            if isinstance(node, ast.Import):

                for alias in node.names:
                    imports.add(alias.name)

            elif isinstance(node, ast.ImportFrom):

                module = node.module or ""

                relative_prefix = "." * node.level

                imports.add(
                    relative_prefix + module
                )

        import_map[file_path] = sorted(imports)

    return import_map


def classify_project_dependencies(project_path=None):
    """
    Classify Python imports into three categories:

    - Internal project modules
    - Python standard-library modules
    - Third-party or unresolved modules

    Does not execute project code.
    """

    if project_path is None:
        project_path = Path(__file__).resolve().parent

    import_map = analyze_python_imports(project_path)

    # Identify Python modules belonging to this project
    project_modules = {
        Path(file_path).stem
        for file_path in import_map
        if Path(file_path).stem != "__init__"
    }

    classified_dependencies = {}

    for file_path, imports in import_map.items():

        categories = {
            "internal": [],
            "standard_library": [],
            "third_party": [],
        }

        for imported_module in imports:

            # Extract the root module name
            module_name = imported_module.lstrip(".").split(".")[0]

            # Relative imports belong to the project
            if imported_module.startswith("."):
                category = "internal"

            elif module_name in project_modules:
                category = "internal"

            elif module_name in sys.stdlib_module_names:
                category = "standard_library"

            else:
                category = "third_party"

            categories[category].append(imported_module)

        classified_dependencies[file_path] = categories

    return classified_dependencies

def build_dependency_map(project_path=None):
    """
    Build a map showing internal dependencies
    between Python files in the project.
    """

    classified = classify_project_dependencies(project_path)

    dependency_map = {}

    for file_path, categories in classified.items():

        dependency_map[file_path] = sorted(
            set(
                module + ".py"
                for module in categories["internal"]
                if not module.startswith(".")
            )
        )

    return dependency_map
def build_project_context(project_path=None):
    """
    Build a text context containing project files
    and their contents.
    """

    if project_path is None:
        project_path = Path(__file__).resolve().parent

    project_files = scan_project(project_path)

    context_parts = []

    for file_path in project_files:

        try:
            content = read_project_file(
                file_path,
                project_path
            )

            context_parts.append(
                f"\n{'=' * 60}\n"
                f"FILE: {file_path}\n"
                f"{'=' * 60}\n"
                f"{content}\n"
            )

        except (ValueError, OSError):
            continue

    return "\n".join(context_parts)

def find_relevant_project_files(query, project_path=None):
    """
    Find project files relevant to a user's question
    using simple keyword matching.
    """

    if project_path is None:
        project_path = Path(__file__).resolve().parent

    project_files = scan_project(project_path)

    stop_words = {
        "how", "does", "what", "where", "when",
        "why", "who", "the", "and", "for", "with",
        "from", "this", "that", "are", "is", "was",
        "were", "work", "works", "about", "explain",
        "show", "tell", "me"
    }

    keywords = {
        word.lower()
        for word in query.split()
        if len(word) > 2 and word.lower() not in stop_words
    }

    relevant_files = []

    for file_path in project_files:

        file_name = Path(file_path).stem.lower()

        try:
            content = read_project_file(
                file_path,
                project_path
            ).lower()

        except (ValueError, OSError):
            continue

        score = 0

        for keyword in keywords:

            if keyword in file_name:
                score += 3

            if keyword in content:
                score += 1

        if score > 0:
            relevant_files.append(
                (file_path, score)
            )

    relevant_files.sort(
        key=lambda item: item[1],
        reverse=True
    )

    return relevant_files