"""Recent documents in the More menu, persisted in settings."""
from meikadocs.settings import load_settings
from test_engine import make_docx
from test_editor_advanced import ready_app


def test_recent_documents_are_remembered_deduplicated_and_persisted(tmp_path):
    app = ready_app(tmp_path)
    try:
        one = make_docx(tmp_path / "one.docx")
        two = make_docx(tmp_path / "two.docx")
        app._activate_document(str(one))
        app._activate_document(str(two))
        app._activate_document(str(one))
        assert app.recent_documents[0] == str(one)
        assert app.recent_documents.count(str(one)) == 1
        assert str(two) in app.recent_documents
        labels = [app.recent_menu.entrycget(i, "label")
                  for i in range(app.recent_menu.index("end") + 1)
                  if app.recent_menu.type(i) != "separator"]
        assert any("one.docx" in label for label in labels), labels
        assert load_settings().get("recent_documents", [])[0] == str(one)
    finally:
        app.destroy()


def test_recent_documents_are_restored_on_the_next_launch(tmp_path):
    first = ready_app(tmp_path)
    try:
        doc = make_docx(tmp_path / "kept.docx")
        first._activate_document(str(doc))
    finally:
        first.destroy()
    second = ready_app(tmp_path)
    try:
        assert str(tmp_path / "kept.docx") in second.recent_documents
        labels = [second.recent_menu.entrycget(i, "label")
                  for i in range(second.recent_menu.index("end") + 1)
                  if second.recent_menu.type(i) != "separator"]
        assert any("kept.docx" in label for label in labels), labels
    finally:
        second.destroy()
