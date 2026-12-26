# API Reference — Production AI Agent

Base URL (in-cluster): `http://ai-agent-svc.ai-agent.svc.cluster.local:8000` (or `http://127.0.0.1:8000` inside the pod).

---

## `GET /health`
Liveness and readiness probe endpoint.

**Response (`200 OK`):**
```json
{
  "status": "ok",
  "model": "amazon.nova-micro-v1:0"
}
```

---

## `GET /metrics/tokens`
Returns current token budget utilization and alert state.

**Response (`200 OK`):**
```json
{
  "used_tokens": 44,
  "limit": 100000,
  "utilization_percent": 0.04,
  "alert_triggered": false
}
```

---

## `POST /agent/query`
Validates the prompt against injection/SSRF guardrails, checks token budget, optionally runs an allowlisted tool, and invokes Amazon Bedrock (`amazon.nova-micro-v1:0`).

**Request Body:**
```json
{
  "prompt": "Reply with OK if Bedrock is reachable.",
  "tool_name": null,
  "tool_args": {}
}
```

**Response (`200 OK`):**
```json
{
  "response": "OK",
  "token_budget": {
    "used_tokens": 44,
    "limit": 100000,
    "utilization_percent": 0.04,
    "alert_triggered": false
  }
}
```

### Error Responses

| HTTP Status | Trigger | Example `detail` |
| :--- | :--- | :--- |
| `400 Bad Request` | Prompt injection, private IP/IMDS probing, or Bedrock `ValidationException` | `"Prompt blocked by security guardrails."` |
| `403 Forbidden` | Non-allowlisted `tool_name` / disallowed namespace, or Bedrock `AccessDeniedException` | `"Bedrock access denied for the configured model or IAM role."` |
| `429 Too Many Requests` | Local `TOKEN_BUDGET_LIMIT` reached 100%, or Bedrock `ThrottlingException` | `"Bedrock rate or daily token quota limit reached. Please retry later."` |
| `502 Bad Gateway` | Upstream Bedrock service error or `BotoCoreError` network/transport failure | `"Unable to reach Amazon Bedrock. Please retry later."` |