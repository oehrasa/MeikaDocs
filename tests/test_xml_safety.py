"""Untrusted DOCX XML must parse without DTD loading or entity expansion."""
from meikadocs.engine import xmlsafe


def test_normal_xml_parses():
    root = xmlsafe.fromstring(b"<root><a>1</a></root>")
    assert root.tag == "root"
    assert root.find("a").text == "1"


def test_internal_entities_not_expanded():
    bomb = (
        b'<!DOCTYPE lolz [<!ENTITY lol "lol"><!ENTITY lol2 "&lol;&lol;&lol;">]>'
        b"<root>&lol2;</root>"
    )
    root = xmlsafe.fromstring(bomb)
    # The entity reference is kept, not expanded into "lollollol".
    text = root.text or ""
    assert "lol" not in text


def test_external_entity_not_loaded(monkeypatch):
    xxe = (
        b'<!DOCTYPE r [<!ENTITY x SYSTEM "file:///etc/passwd">]>'
        b"<r>&x;</r>"
    )
    root = xmlsafe.fromstring(xxe)
    assert "root:" not in (root.text or "")
