"""Block-language markers: hidden bookmarks carrying a chosen language."""
import re

from lxml import etree

from meikadocs.languages import LANGUAGES
from meikadocs.engine.ooxml import qn

_LANG_BOOKMARK_PREFIX = "_MeikaDocsLang_"


def _parse_lang_bookmark(name):
    if not name or not name.startswith(_LANG_BOOKMARK_PREFIX):
        return None
    token = re.sub(r"(_copy\d*)+$", "", name[len(_LANG_BOOKMARK_PREFIX):])
    if token == "objective_c":
        token = "objective-c"
    return token if token in LANGUAGES else None


def _paragraph_block_language(para):
    """Persisted block language marked on this paragraph, or None (first wins)."""
    for child in para:
        if child.tag == qn("w:bookmarkStart"):
            language = _parse_lang_bookmark(child.get(qn("w:name")))
            if language:
                return language
    return None


def _remove_lang_bookmarks(para):
    doomed_ids = set()
    for child in list(para):
        if child.tag == qn("w:bookmarkStart") \
                and _parse_lang_bookmark(child.get(qn("w:name"))) is not None:
            doomed_ids.add(child.get(qn("w:id")))
            para.remove(child)
    if doomed_ids:
        for child in list(para):
            if child.tag == qn("w:bookmarkEnd") and child.get(qn("w:id")) in doomed_ids:
                para.remove(child)


def _insert_lang_bookmark(root, para, language):
    used = {int(el.get(qn("w:id"))) for el in root.iter(qn("w:bookmarkStart"))
            if (el.get(qn("w:id")) or "").isdigit()}
    new_id = str(max(used, default=-1) + 1)
    # Bookmark names must be unique document-wide (Word keeps only the last
    # of a repeated name); allocate _copyN suffixes the parser strips.
    existing = {el.get(qn("w:name")) for el in root.iter(qn("w:bookmarkStart"))}
    base_name = _LANG_BOOKMARK_PREFIX + language.replace("-", "_")
    name = base_name
    if name in existing:
        name = base_name + "_copy"
        suffix = 2
        while name in existing:
            name = "%s_copy%d" % (base_name, suffix)
            suffix += 1
    start_el = etree.Element(qn("w:bookmarkStart"))
    start_el.set(qn("w:id"), new_id)
    start_el.set(qn("w:name"), name)
    end_el = etree.Element(qn("w:bookmarkEnd"))
    end_el.set(qn("w:id"), new_id)
    pos = 1 if len(para) and para[0].tag == qn("w:pPr") else 0
    para.insert(pos, end_el)
    para.insert(pos, start_el)
