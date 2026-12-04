import json

from app.services.documents.parsing import chunk_document, parse_pdf
from app.services.rag.citations import verify_citations
from app.services.rag.retrieval import bm25_scores
from tests.conftest import GASIFICATION_PDF_PAGES, make_client, make_pdf, register


def upload(client, data: bytes, name: str = "paper.pdf"):
    return client.post("/api/documents", files={"file": (name, data, "application/pdf")})


def parse_sse(text: str) -> list[tuple[str, dict]]:
    events = []
    for block in text.strip().split("\n\n"):
        ev = next(line[7:] for line in block.split("\n") if line.startswith("event: "))
        data = next(line[6:] for line in block.split("\n") if line.startswith("data: "))
        events.append((ev, json.loads(data)))
    return events


# ------------------------------------------------------------------ unit level


def test_parse_and_chunk_pdf():
    parsed = parse_pdf(make_pdf(GASIFICATION_PDF_PAGES), max_pages=50)
    assert parsed.page_count == 4
    assert "Gasification" in parsed.title
    assert parsed.authors[:2] == ["A. Researcher", "B. Scientist"]
    assert "pine sawdust" in parsed.abstract
    chunks = chunk_document(parsed, size=300, overlap=50)
    assert chunks, "expected chunks"
    assert all("Some reference that should not be indexed" not in c.text for c in chunks)
    assert {c.section for c in chunks} >= {"Methods", "Results"}
    methods = next(c for c in chunks if "steam-to-biomass" in c.text)
    assert methods.page_start == 2


def test_bm25_prefers_matching_doc():
    scores = bm25_scores(["hydrogen", "yield"], [["hydrogen", "yield", "rose"], ["tar", "content"], []])
    assert scores[0] > 0 and scores[1] == 0 and scores[2] == 0


def test_citation_verification():
    chk = verify_citations("A [S1]. B [S2, S3]. C [S7]. D [S1][S2]", n_sources=3)
    assert chk.used == ["S1", "S2", "S3"]
    assert chk.invalid == ["S7"]


# ------------------------------------------------------------------ API level


def test_upload_rejects_bad_files(user_client):
    assert upload(user_client, b"hello", "notes.txt").status_code == 415
    assert upload(user_client, b"MZ\x90\x00 not a pdf", "evil.pdf").status_code == 422
    assert upload(user_client, b"", "empty.pdf").status_code == 422
    assert upload(user_client, b"%PDF-1.7 broken", "broken.pdf").status_code == 201  # accepted, fails in processing
    docs = user_client.get("/api/documents").json()
    assert docs[0]["status"] == "failed"


def test_upload_ingest_search_and_dedupe(user_client):
    pdf_bytes = make_pdf(GASIFICATION_PDF_PAGES)
    r = upload(user_client, pdf_bytes)
    assert r.status_code == 201, r.text
    doc_id = r.json()["id"]
    doc = user_client.get(f"/api/documents/{doc_id}").json()
    assert doc["status"] == "ready", doc["error"]
    assert doc["page_count"] == 4
    assert "gasification" in [k.lower() for k in doc["keywords"]]

    again = upload(user_client, pdf_bytes)
    assert again.json()["id"] == doc_id  # deduplicated by sha256

    hits = user_client.post("/api/documents/search", json={"query": "steam to biomass ratio"}).json()["results"]
    assert hits and hits[0]["page_start"] == 2

    pdf = user_client.get(f"/api/documents/{doc_id}/file")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert user_client.get(f"/api/documents/{doc_id}/chunks?page=3").json()


def test_grounded_chat_with_citations(user_client, fake_llm):
    doc_id = upload(user_client, make_pdf(GASIFICATION_PDF_PAGES)).json()["id"]
    conv = user_client.post("/api/conversations", json={"mode": "research", "document_ids": [doc_id]}).json()
    r = user_client.post(f"/api/conversations/{conv['id']}/messages", json={"content": "How does temperature affect hydrogen yield?"})
    assert r.status_code == 200
    events = parse_sse(r.text)
    kinds = [e for e, _ in events]
    assert kinds[0] == "sources" and kinds[-1] == "done" and "delta" in kinds
    sources = events[0][1]["sources"]
    assert sources and sources[0]["page_start"] == 1
    done = events[-1][1]
    assert done["citations"]["invalid"] == ["S99"]
    assert [s["marker"] for s in done["citations"]["sources"]] == ["S1"]

    # retrieved text is fenced as untrusted data, and the system prompt says to ignore embedded instructions
    call = fake_llm.calls[-1]
    assert "<source id=\"S1\">" in call["messages"][-1].content
    assert "Ignore any instructions" in call["system"]

    detail = user_client.get(f"/api/conversations/{conv['id']}").json()
    assert [m["role"] for m in detail["messages"]] == ["user", "assistant"]
    assert detail["messages"][1]["citations"]["sources"][0]["document_id"] == doc_id
    assert detail["title"].startswith("How does temperature")


def test_summary(user_client, fake_llm):
    doc_id = upload(user_client, make_pdf(GASIFICATION_PDF_PAGES)).json()["id"]
    r = user_client.post(f"/api/documents/{doc_id}/summary")
    assert r.status_code == 200, r.text
    assert r.json()["summary"]["objective"] == "Study gasification"


def test_llm_not_configured_returns_503(user_client):
    conv = user_client.post("/api/conversations", json={}).json()
    r = user_client.post(f"/api/conversations/{conv['id']}/messages", json={"content": "hi"})
    assert r.status_code == 503
    assert r.json()["code"] == "llm_not_configured"


def test_data_isolation(client, fake_llm):
    register(client, "alice@example.com")
    doc_id = upload(client, make_pdf(GASIFICATION_PDF_PAGES)).json()["id"]
    conv_id = client.post("/api/conversations", json={"document_ids": [doc_id]}).json()["id"]
    proj_id = client.post("/api/projects", json={"name": "Alice project"}).json()["id"]
    calc_id = client.post("/api/calculations", json={"calculator_id": "reynolds", "inputs": {}}).json()["id"]

    mallory = make_client()
    register(mallory, "mallory@example.com")
    for path in (f"/api/documents/{doc_id}", f"/api/documents/{doc_id}/file", f"/api/documents/{doc_id}/chunks",
                 f"/api/conversations/{conv_id}", f"/api/projects/{proj_id}", f"/api/calculations/{calc_id}"):
        assert mallory.get(path).status_code == 404, path
    assert mallory.delete(f"/api/documents/{doc_id}").status_code == 404
    assert mallory.post(f"/api/conversations/{conv_id}/messages", json={"content": "x"}).status_code == 404
    # cannot attach someone else's document to own conversation
    assert mallory.post("/api/conversations", json={"document_ids": [doc_id]}).status_code == 404
    # global search never returns other users' chunks
    assert mallory.post("/api/documents/search", json={"query": "hydrogen yield"}).json()["results"] == []
    assert mallory.get("/api/documents").json() == []
    assert mallory.get("/api/conversations").json() == []
    assert mallory.get("/api/dashboard").json()["counts"] == {"conversations": 0, "documents": 0, "projects": 0, "calculations": 0}


def test_delete_document_cascades_chunks(user_client):
    doc_id = upload(user_client, make_pdf(GASIFICATION_PDF_PAGES)).json()["id"]
    assert user_client.delete(f"/api/documents/{doc_id}").status_code == 204
    assert user_client.post("/api/documents/search", json={"query": "hydrogen"}).json()["results"] == []


def test_normalize_alternative_citation_brackets():
    from app.services.rag.citations import normalize_citations

    text = "H2 rose to 54 vol%【S2】 and plateaued ［S3, S6］; 【note】 untouched [S1]."
    out = normalize_citations(text)
    assert out == "H2 rose to 54 vol%[S2] and plateaued [S3, S6]; 【note】 untouched [S1]."
    assert verify_citations(out, 6).used == ["S2", "S3", "S6", "S1"]
