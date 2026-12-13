"""Language names and file-extension mapping used by the GUI."""

LANGUAGES = ["text", "python", "c", "cpp", "java", "javascript", "typescript",
             "html", "css", "sql", "bash", "json", "xml", "ruby",
             "php", "go", "rust",
             # curated expansion (Pygments supports far more; these are the common ones)
             "kotlin", "swift", "scala", "dart", "r", "julia", "lua", "perl",
             "haskell", "elixir", "erlang", "clojure", "objective-c", "powershell",
             "groovy", "solidity", "zig", "nim", "fortran", "matlab", "vbnet",
             "yaml", "toml", "ini", "dockerfile", "makefile", "graphql", "latex",
             "vue"]
EXT_LANG = {
    ".txt": "text", ".text": "text",
    ".py": "python", ".c": "c", ".h": "c", ".cpp": "cpp", ".cc": "cpp",
    ".java": "java", ".js": "javascript", ".ts": "typescript",
    ".html": "html", ".css": "css", ".sql": "sql", ".sh": "bash",
    ".json": "json", ".xml": "xml", ".rb": "ruby", ".php": "php",
    ".go": "go", ".rs": "rust",
    ".kt": "kotlin", ".kts": "kotlin", ".swift": "swift", ".scala": "scala",
    ".dart": "dart", ".r": "r", ".jl": "julia", ".lua": "lua", ".pl": "perl",
    ".pm": "perl", ".hs": "haskell", ".ex": "elixir", ".exs": "elixir",
    ".erl": "erlang", ".clj": "clojure", ".cljs": "clojure", ".m": "objective-c",
    ".ps1": "powershell", ".groovy": "groovy", ".sol": "solidity", ".zig": "zig",
    ".nim": "nim", ".f90": "fortran", ".f": "fortran",
    ".yaml": "yaml", ".yml": "yaml", ".toml": "toml", ".ini": "ini", ".cfg": "ini",
    ".tex": "latex", ".graphql": "graphql", ".gql": "graphql", ".vue": "vue",
}
