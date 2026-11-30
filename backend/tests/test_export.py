import io

from docx import Document

from app.export import build_docx, patch_docx


def _make_docx(paragraphs: list[str]) -> bytes:
    doc = Document()
    for p in paragraphs:
        doc.add_paragraph(p)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def test_patch_docx_replaces_one_line_in_place(tmp_path):
    path = tmp_path / "doc.docx"
    path.write_bytes(_make_docx(["Tuition is 24,000,000 UZS.", "The library is open until 21:00."]))

    old_text = "Tuition is 24,000,000 UZS.\nThe library is open until 21:00."
    new_text = "Tuition is 24,000,000 UZS. Late payments incur a 10% surcharge.\nThe library is open until 21:00."

    patched = patch_docx(path, old_text, new_text)
    assert patched is not None

    doc = Document(io.BytesIO(patched))
    assert [p.text for p in doc.paragraphs] == new_text.split("\n")


def test_patch_docx_refuses_when_structure_changed(tmp_path):
    path = tmp_path / "doc.docx"
    path.write_bytes(_make_docx(["Only one paragraph here."]))

    old_text = "Only one paragraph here."
    new_text = "Only one paragraph here.\nA brand new second paragraph."  # line count changed

    assert patch_docx(path, old_text, new_text) is None


def test_patch_docx_refuses_when_live_file_drifted(tmp_path):
    path = tmp_path / "doc.docx"
    path.write_bytes(_make_docx(["Something completely different."]))

    assert patch_docx(path, "This is not what's in the file.", "New text") is None


def test_build_docx_contains_page_headings_and_text():
    data = build_docx("Handbook.pdf", ["First page content.", "Second page content."])
    doc = Document(io.BytesIO(data))
    text = "\n".join(p.text for p in doc.paragraphs)
    assert "Page 1" in text and "Page 2" in text
    assert "First page content." in text
    assert "Second page content." in text


def test_build_docx_skips_page_headings_for_single_page():
    data = build_docx("Note.txt", ["Just one page of content."])
    doc = Document(io.BytesIO(data))
    text = "\n".join(p.text for p in doc.paragraphs)
    assert "Page 1" not in text
    assert "Just one page of content." in text
