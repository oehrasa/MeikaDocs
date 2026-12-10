"""The language list only advertises lexers Pygments really has."""
from meikadocs.languages import EXT_LANG, LANGUAGES


def test_every_language_is_a_real_pygments_lexer():
    from pygments.lexers import get_lexer_by_name
    for name in LANGUAGES:
        get_lexer_by_name(name)          # raises ClassNotFound if unsupported


def test_every_extension_maps_to_a_listed_language():
    assert set(EXT_LANG.values()) <= set(LANGUAGES)
