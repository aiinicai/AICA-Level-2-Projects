def test_feedback_flow(client):
    m = client.post("/api/members", json={"name": "Rahul"}).json()["id"]
    assert client.get("/api/feedback").json()["items"] == []
    a = client.post("/api/feedback", json={"member_id": m, "kind": "bug", "text": "  Button too small <b>  ", "screen": "Reports"}).json()["id"]
    b = client.post("/api/feedback", json={"kind": "idea", "text": "Add dark mode"}).json()["id"]
    items = client.get("/api/feedback").json()["items"]
    assert [i["id"] for i in items] == [b, a]                           # newest first
    assert items[1]["member"] == "Rahul" and items[1]["text"] == "Button too small <b>" and items[1]["screen"] == "Reports"
    assert client.put(f"/api/feedback/{b}", json={"status": "done"}).status_code == 200
    assert [i["id"] for i in client.get("/api/feedback").json()["items"]] == [a, b]   # done ones go to the bottom
    assert client.put("/api/feedback/999", json={"status": "done"}).status_code == 404
    assert client.put(f"/api/feedback/{a}", json={"status": "later"}).status_code == 422


def test_feedback_validation_and_member_delete(client):
    m = client.post("/api/members", json={"name": "Rahul"}).json()["id"]
    assert client.post("/api/feedback", json={"text": ""}).status_code == 422
    assert client.post("/api/feedback", json={"text": "   "}).status_code == 422
    assert client.post("/api/feedback", json={"text": "x" * 1001}).status_code == 422
    assert client.post("/api/feedback", json={"text": "x", "kind": "rant"}).status_code == 422
    assert client.post("/api/feedback", json={"text": "x", "member_id": 99}).status_code == 404
    client.post("/api/feedback", json={"text": "keep me", "member_id": m})
    assert client.delete(f"/api/members/{m}").status_code in (200, 204)
    it = client.get("/api/feedback").json()["items"]
    assert len(it) == 1 and it[0]["member"] == ""                       # the note stays even if the person is removed
