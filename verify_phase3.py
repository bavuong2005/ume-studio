"""Phase 3 live checks; reads the key without printing it."""
import json
import time
from pathlib import Path

import httpx
from dotenv import dotenv_values

BASE = "https://vule2552005--gemma4-crack-chatbot-serve.us-east.modal.run"
key = dotenv_values(".secrets/chatbot.env")["CHATBOT_API_KEY"]
headers = {"Authorization": f"Bearer {key}"}
results = {"base_url": BASE}
with httpx.Client(timeout=210) as client:
    started = time.monotonic()
    for _ in range(60):
        response = client.get(BASE + "/health")
        if response.status_code != 503:
            break
        time.sleep(2)
    results["health"] = {"status": response.status_code, "body": response.json(), "seconds": round(time.monotonic()-started, 2)}
    print("HEALTH", results["health"], flush=True)
    response.raise_for_status()
    payload = {"model": "gemma-4-31b-crack", "messages": [{"role": "user", "content": "Chào bạn, hãy tự giới thiệu trong 2 câu bằng tiếng Việt."}], "temperature": 0.7, "top_p": 0.95, "repeat_penalty": 1.2, "max_tokens": 128}
    for name, auth in [("missing_key", {}), ("wrong_key", {"Authorization": "Bearer invalid-gate-test"})]:
        response = client.post(BASE + "/v1/chat/completions", headers=auth, json=payload)
        results[name] = response.status_code
        print(name, response.status_code, flush=True)
        assert response.status_code == 401
    response = client.post(BASE + "/v1/chat/completions", headers=headers, json=payload)
    response.raise_for_status()
    body = response.json()
    for choice in body.get("choices", []):
        choice.get("message", {}).pop("reasoning_content", None)
    results["completion"] = body
    print("COMPLETION", json.dumps(body, ensure_ascii=False), flush=True)
    if not body["choices"][0]["message"].get("content"):
        results["original_128_token_completion"] = body
        payload["chat_template_kwargs"] = {"enable_thinking": False}
        response = client.post(BASE + "/v1/chat/completions", headers=headers, json=payload)
        response.raise_for_status()
        body = response.json()
        for choice in body.get("choices", []):
            choice.get("message", {}).pop("reasoning_content", None)
        results["completion"] = body
        print("COMPLETION_THINKING_DISABLED", json.dumps(body, ensure_ascii=False), flush=True)
    assert body["choices"][0]["message"].get("content")
    payload["messages"] = [{"role": "user", "content": "Reply in one short English sentence: what is a chatbot?"}]
    payload["stream"] = True
    fragments = []
    done = False
    with client.stream("POST", BASE + "/v1/chat/completions", headers=headers, json=payload) as stream:
        stream.raise_for_status()
        for line in stream.iter_lines():
            if not line.startswith("data: "):
                continue
            value = line[6:]
            if value == "[DONE]":
                done = True
                break
            chunk = json.loads(value)
            for choice in chunk.get("choices", []):
                content = choice.get("delta", {}).get("content")
                if content:
                    fragments.append(content)
    results["stream"] = {"chunks": len(fragments), "done": done, "text": "".join(fragments)}
    print("STREAM", results["stream"], flush=True)
    assert fragments and done
Path("artifacts/checks").mkdir(parents=True, exist_ok=True)
Path("artifacts/checks/PHASE_3_CHECKS.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
print("GATE_3_API_OK", flush=True)


