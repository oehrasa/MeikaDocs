"""Parsing of untrusted DOCX XML: no DTD, no entity expansion, no network."""
from lxml import etree


def _parser():
    return etree.XMLParser(
        resolve_entities=False,
        load_dtd=False,
        no_network=True,
        huge_tree=False,
        remove_blank_text=False,
    )


def fromstring(data):
    """Parse XML from a document without expanding entities or loading DTDs."""
    return etree.fromstring(data, parser=_parser())
