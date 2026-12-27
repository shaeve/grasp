from fastapi.testclient import TestClient
import main

client = TestClient(main.app)

BODY = {
    "book_title": "Deep Learning",
    "grasp": 50, "level": 2, "xp": 100,
    "chapters_tested": 2, "total_chapters": 3,
    "notes_generated": False, "flashcards_decks": 1,
    "tested_chapters": [
        {"number": 2, "title": "Backprop", "mastery": 20},
        {"number": 1, "title": "Intro", "mastery": 90},
    ],
}


def test_study_plan_returns_plan(monkeypatch):
    captured = {}

    def fake_complete(messages, **kwargs):
        captured["messages"] = messages
        return "  Focus on Backprop next.  "

    monkeypatch.setattr(main.llm, "complete", fake_complete)
    r = client.post("/report/study-plan", json=BODY)
    assert r.status_code == 200
    assert r.json() == {"plan": "Focus on Backprop next."}
    # prompt is grounded in the provided numbers
    blob = " ".join(m["content"] for m in captured["messages"])
    assert "Deep Learning" in blob
    assert "Backprop" in blob
    assert "20" in blob


def test_study_plan_no_tested_chapters(monkeypatch):
    monkeypatch.setattr(main.llm, "complete", lambda messages, **k: "Take a quiz to begin.")
    body = {**BODY, "chapters_tested": 0, "tested_chapters": []}
    r = client.post("/report/study-plan", json=body)
    assert r.status_code == 200
    assert r.json()["plan"] == "Take a quiz to begin."


def test_study_plan_llm_failure_returns_error(monkeypatch):
    def boom(messages, **kwargs):
        raise RuntimeError("No API key configured for this provider.")

    monkeypatch.setattr(main.llm, "complete", boom)
    r = client.post("/report/study-plan", json=BODY)
    assert r.status_code == 502
