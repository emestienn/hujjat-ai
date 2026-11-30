import json


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "provider": "demo", "semantic_search": False, "documents": 0}


def test_upload_list_delete(client, uploaded):
    assert uploaded["filename"] == "student-handbook.pdf"
    assert uploaded["pages"] == 4
    assert uploaded["chunks"] >= 4

    docs = client.get("/api/documents").json()
    assert [d["id"] for d in docs] == [uploaded["id"]]

    assert client.delete(f"/api/documents/{uploaded['id']}").status_code == 204
    assert client.get("/api/documents").json() == []
    assert client.delete(f"/api/documents/{uploaded['id']}").status_code == 404


def test_upload_rejects_unsupported_type(client):
    r = client.post("/api/documents", files={"file": ("x.exe", b"MZ...", "application/octet-stream")})
    assert r.status_code == 415


def test_upload_rejects_empty_file(client):
    r = client.post("/api/documents", files={"file": ("x.txt", b"", "text/plain")})
    assert r.status_code == 400


def test_chat_returns_answer_with_cited_page(client, uploaded):
    r = client.post("/api/chat", json={"question": "What is the retake fee for a failed exam?"})
    assert r.status_code == 200
    body = r.json()
    assert body["provider"] == "demo"
    assert body["sources"][0]["page"] == 2
    assert "500,000 UZS" in body["answer"]
    assert "[1]" in body["answer"]


def test_chat_in_uzbek(client, uploaded):
    body = client.post("/api/chat", json={"question": "Kutubxona soat nechagacha ishlaydi?"}).json()
    assert body["sources"][0]["page"] == 3
    assert "21:00" in body["answer"]
    assert body["answer"].startswith("Hujjatlaringizdan")


def test_chat_without_documents_says_not_found(client):
    body = client.post("/api/chat", json={"question": "Сколько стоит обучение?"}).json()
    assert body["sources"] == []
    assert body["answer"].startswith("В загруженных документах")


def test_chat_validation(client):
    assert client.post("/api/chat", json={"question": ""}).status_code == 422


def test_chat_reports_provider_errors(client, uploaded):
    def boom(question, sources, history):
        def gen():
            raise RuntimeError("quota exceeded")
            yield  # makes this a generator, matching Provider.stream's contract

        return gen()

    client.app.state.services.provider.stream = boom
    r = client.post("/api/chat", json={"question": "What is the retake fee for a failed exam?"})
    assert r.status_code == 502
    assert "quota exceeded" in r.json()["detail"]


def test_stream_sends_sources_tokens_done(client, uploaded):
    with client.stream(
        "POST", "/api/chat/stream", json={"question": "When is the first instalment due?"}
    ) as r:
        assert r.headers["content-type"].startswith("text/event-stream")
        raw = "".join(r.iter_text())

    events = []
    for block in raw.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.split("\n"))
        events.append((lines["event"], json.loads(lines["data"])))

    names = [e for e, _ in events]
    assert names[0] == "meta" and names[1] == "sources" and names[-1] == "done"
    assert names.count("token") > 3
    answer = "".join(d for e, d in events if e == "token")
    assert "15 September" in answer


def test_chat_creates_and_fills_a_conversation(client, uploaded):
    body = client.post(
        "/api/chat", json={"question": "What is the retake fee for a failed exam?"}
    ).json()
    conv_id = body["conversation_id"]
    assert conv_id

    conv = client.get(f"/api/conversations/{conv_id}").json()
    assert conv["title"] == "What is the retake fee for a failed exam?"
    assert [m["role"] for m in conv["messages"]] == ["user", "assistant"]
    assert conv["messages"][1]["sources"][0]["page"] == 2

    # a second question in the same conversation appends, it doesn't start a new one
    client.post(
        "/api/chat", json={"question": "And the library hours?", "conversation_id": conv_id}
    )
    conv = client.get(f"/api/conversations/{conv_id}").json()
    assert len(conv["messages"]) == 4
    assert conv["message_count"] == 4


def test_chat_rejects_unknown_conversation(client, uploaded):
    r = client.post(
        "/api/chat", json={"question": "Hi", "conversation_id": "does-not-exist"}
    )
    assert r.status_code == 404


def test_conversations_list_rename_delete(client):
    created = client.post("/api/conversations", json={}).json()
    assert created["title"] == "New chat"
    assert created["message_count"] == 0

    listed = client.get("/api/conversations").json()
    assert [c["id"] for c in listed] == [created["id"]]

    renamed = client.patch(f"/api/conversations/{created['id']}", json={"title": "Scholarship rules"})
    assert renamed.json()["title"] == "Scholarship rules"

    assert client.delete(f"/api/conversations/{created['id']}").status_code == 204
    assert client.get("/api/conversations").json() == []
    assert client.get(f"/api/conversations/{created['id']}").status_code == 404
