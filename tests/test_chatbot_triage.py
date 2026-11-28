from app.chatbot_triage import DISCLAIMER

def test_emergency_message_redirects_to_samu(client):
    r = client.post("/api/v1/chatbot/triage", json={"message": "j'ai une douleur thoracique et je ne peux pas respirer"})
    assert r.status_code == 200
    assert r.json()["level"] == "emergency"
    assert "SAMU" in r.json()["message"]

def test_normal_message_gets_orientation(client):
    r = client.post("/api/v1/chatbot/triage", json={"message": "j'ai un petit rhume depuis deux jours"})
    assert r.status_code == 200
    assert r.json()["level"] == "orientation"

def test_disclaimer_always_present(client):
    for msg in ["douleur thoracique", "mal de tete leger"]:
        r = client.post("/api/v1/chatbot/triage", json={"message": msg})
        assert r.json()["disclaimer"] == DISCLAIMER

def test_accents_are_ignored_in_red_flags(client):
    r = client.post("/api/v1/chatbot/triage", json={"message": "DIFFICULTÉ À RESPIRER"})
    assert r.json()["level"] == "emergency"

def test_empty_message_rejected(client):
    r = client.post("/api/v1/chatbot/triage", json={"message": ""})
    assert r.status_code == 422
