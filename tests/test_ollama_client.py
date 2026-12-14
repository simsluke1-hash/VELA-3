import ai.ollama_client as client


def test_chat_disables_thinking_and_bounds_generation(monkeypatch):
    captured = {}

    def fake_request(path, method="GET", payload=None, timeout=20):
        captured.update(payload)
        return {"message": {"content": '{"ok":true}'}, "done_reason": "stop"}

    monkeypatch.setattr(client, "_request_json", fake_request)
    result = client.chat("qwen3.5:4b", [{"role": "user", "content": "return json"}],
                         format_schema={"type": "object"}, think=False, num_predict=512)

    assert result == '{"ok":true}'
    assert captured["think"] is False
    assert captured["options"]["num_predict"] == 512
    assert captured["options"]["num_ctx"] == 8192


def test_chat_clamps_generation_limit(monkeypatch):
    captured = {}

    def fake_request(path, method="GET", payload=None, timeout=20):
        captured.update(payload)
        return {"message": {"content": "ok"}}

    monkeypatch.setattr(client, "_request_json", fake_request)
    client.chat("model", [], num_predict=5000)
    assert captured["options"]["num_predict"] == 1024
