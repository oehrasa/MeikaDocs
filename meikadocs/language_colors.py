"""Language identity colours for the preview label.

Taken from GitHub Linguist's ``languages.yml`` (the data behind github.com's
language colours): https://github.com/github-linguist/linguist

Presentation only: these colours never influence code detection. They are
adjusted for contrast against the preview background before use.
"""
LANGUAGE_COLORS = {
    "python": "#3572A5", "c": "#555555", "cpp": "#f34b7d", "java": "#b07219",
    "javascript": "#f1e05a", "typescript": "#3178c6", "html": "#e34c26", "css": "#663399",
    "sql": "#e38c00", "bash": "#89e051", "json": "#292929", "xml": "#0060ac",
    "ruby": "#701516", "php": "#4F5D95", "go": "#00ADD8", "rust": "#dea584",
    "kotlin": "#A97BFF", "swift": "#F05138", "scala": "#c22d40", "dart": "#00B4AB",
    "r": "#198CE7", "julia": "#a270ba", "lua": "#000080", "perl": "#0298c3",
    "haskell": "#5e5086", "elixir": "#8847B9", "erlang": "#B83998", "clojure": "#db5855",
    "objective-c": "#438eff", "powershell": "#012456", "groovy": "#4298b8",
    "solidity": "#AA6746", "zig": "#ec915c", "nim": "#ffc200", "fortran": "#4d41b1",
    "matlab": "#e16737", "vbnet": "#945db7", "yaml": "#cb171e", "toml": "#9c4221",
    "ini": "#d1dbe0", "dockerfile": "#384d54", "makefile": "#427819",
    "graphql": "#e10098", "latex": "#3D6117", "vue": "#41b883",
}
DEFAULT_LANGUAGE_COLOR = "#777777"


def _rgb(color):
    value = color.lstrip("#")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def _hex(rgb):
    return "#%02X%02X%02X" % tuple(max(0, min(255, int(round(v)))) for v in rgb)


def luminance(color):
    parts = []
    for value in _rgb(color):
        value /= 255.0
        parts.append(value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4)
    return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]


def contrast(first, second):
    high, low = sorted((luminance(first), luminance(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def ensure_contrast(color, background, minimum=3.0):
    """Darken/lighten `color` towards black/white until it reads on `background`."""
    if contrast(color, background) >= minimum:
        return color.upper()
    target = (0, 0, 0) if luminance(background) > 0.5 else (255, 255, 255)
    source = _rgb(color)
    for step in range(1, 11):
        blended = tuple(a + (b - a) * step / 10.0 for a, b in zip(source, target))
        candidate = _hex(blended)
        if contrast(candidate, background) >= minimum:
            return candidate
    return _hex(target)
