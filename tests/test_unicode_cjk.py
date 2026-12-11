"""Chinese/CJK text: UTF-8 round-trip and language handling."""
import insert_highlighted_code as engine
from test_engine import make_docx


CHINESE_CODE = '''# 计算总和
变量 = 0
for 项目 in [1, 2, 3]:
    变量 += 项目
print("总和:", 变量)
'''


def test_chinese_code_round_trips_through_the_document(tmp_path):
    doc = make_docx(tmp_path / "cjk.docx")
    engine.insert_code(doc, CHINESE_CODE, 0, backup=False, language="python")
    _, data = engine.load(doc)
    ranges, noise, members, scores = engine.detect_code_block_ranges(data)
    assert ranges
    text = engine.code_block_text(data, ranges[0][0], ranges[0][1], skip_indexes=noise)
    assert text.strip() == CHINESE_CODE.strip()


def test_chinese_comments_and_identifiers_are_python():
    assert engine.guess_language(CHINESE_CODE) == "python"
    engine_repair = __import__("meikadocs.engine.repair", fromlist=["repair_python_indent"])
    repaired, warnings = engine_repair.repair_python_indent(CHINESE_CODE.split("\n"))
    assert repaired == CHINESE_CODE.split("\n") or not warnings


def test_the_font_list_offers_a_cjk_monospace_font():
    from meikadocs.app import FONT_CHOICES
    assert any("CJK" in name or "中文" in name for name in FONT_CHOICES), FONT_CHOICES
