import json


def _events(raw: str) -> list[tuple[str, dict]]:
    out = []
    for block in raw.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.split("\n"))
        out.append((lines["event"], json.loads(lines["data"])))
    return out


def test_edit_locates_passage_and_streams_whole_page_revision(client, uploaded):
    with client.stream(
        "POST",
        "/api/edit/stream",
        json={"document_id": uploaded["id"], "instruction": "Add that late payments incur a 10% surcharge."},
    ) as r:
        assert r.headers["content-type"].startswith("text/event-stream")
        events = _events("".join(r.iter_text()))

    names = [e for e, _ in events]
    assert names[0] == "target" and names[-1] == "done"
    assert names.count("token") > 3

    target = events[0][1]
    assert target["document_id"] == uploaded["id"]
    assert target["filename"] == uploaded["filename"]
    assert target["original_text"]

    revised = next(d for e, d in events if e == "done")["text"]
    assert revised.startswith(target["original_text"])
    assert "surcharge" in revised.lower()


def test_edit_apply_persists_the_new_page_text_and_reindexes(client, uploaded):
    with client.stream(
        "POST",
        "/api/edit/stream",
        json={"document_id": uploaded["id"], "instruction": "Note a 10% surcharge for late payments."},
    ) as r:
        events = _events("".join(r.iter_text()))
    target = events[0][1]
    revised = next(d for e, d in events if e == "done")["text"]

    r = client.post("/api/edit/apply", json={"document_id": uploaded["id"], "page": target["page"], "text": revised})
    assert r.status_code == 200

    pages = client.get(f"/api/documents/{uploaded['id']}/pages").json()
    updated = next(p for p in pages if p["page"] == target["page"])
    assert updated["text"] == revised
    assert "surcharge" in updated["text"].lower()

    # the search index for that page was rebuilt from the new text, so asking about it works
    chat = client.post(
        "/api/chat", json={"question": "surcharge late payments", "document_ids": [uploaded["id"]]}
    ).json()
    assert any("surcharge" in s["text"].lower() for s in chat["sources"])


def test_edit_rejects_unknown_document(client):
    r = client.post("/api/edit/stream", json={"document_id": "no-such-doc", "instruction": "Fix it"})
    assert r.status_code == 404


def test_edit_apply_rejects_unknown_page(client, uploaded):
    r = client.post("/api/edit/apply", json={"document_id": uploaded["id"], "page": 999, "text": "new text"})
    assert r.status_code == 404


def test_export_downloads_a_docx_with_current_content(client, uploaded):
    r = client.get(f"/api/documents/{uploaded['id']}/export")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    assert "attachment" in r.headers["content-disposition"]


def test_export_rejects_unknown_document(client):
    assert client.get("/api/documents/no-such-doc/export").status_code == 404
