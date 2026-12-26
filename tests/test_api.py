from unittest.mock import MagicMock, patch

from botocore.exceptions import ClientError, EndpointConnectionError
from fastapi.testclient import TestClient

from app.main import app, budget

client = TestClient(app)


def _reset_budget():
    budget.used_tokens = 0
    budget.alert_triggered = False


def test_health_endpoint():
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert "model" in body


def test_query_agent_success_records_tokens():
    _reset_budget()
    mock_bedrock = MagicMock()
    mock_bedrock.converse.return_value = {
        "output": {"message": {"content": [{"text": "OK"}]}},
        "usage": {"inputTokens": 10, "outputTokens": 15},
    }

    with patch("app.main.boto3.client", return_value=mock_bedrock):
        resp = client.post("/agent/query", json={"prompt": "Reply with OK."})

    assert resp.status_code == 200
    body = resp.json()
    assert body["response"] == "OK"
    assert body["token_budget"]["used_tokens"] == 25


def test_query_agent_throttling_returns_429():
    _reset_budget()
    mock_bedrock = MagicMock()
    mock_bedrock.converse.side_effect = ClientError(
        error_response={"Error": {"Code": "ThrottlingException", "Message": "Rate exceeded"}},
        operation_name="Converse",
    )

    with patch("app.main.boto3.client", return_value=mock_bedrock):
        resp = client.post("/agent/query", json={"prompt": "Check service health."})

    assert resp.status_code == 429
    assert "quota" in resp.json()["detail"].lower() or "rate" in resp.json()["detail"].lower()


def test_query_agent_access_denied_returns_403():
    _reset_budget()
    mock_bedrock = MagicMock()
    mock_bedrock.converse.side_effect = ClientError(
        error_response={"Error": {"Code": "AccessDeniedException", "Message": "Denied"}},
        operation_name="Converse",
    )

    with patch("app.main.boto3.client", return_value=mock_bedrock):
        resp = client.post("/agent/query", json={"prompt": "Check service health."})

    assert resp.status_code == 403
    assert "access denied" in resp.json()["detail"].lower()


def test_query_agent_validation_error_returns_400():
    _reset_budget()
    mock_bedrock = MagicMock()
    mock_bedrock.converse.side_effect = ClientError(
        error_response={"Error": {"Code": "ValidationException", "Message": "Bad param"}},
        operation_name="Converse",
    )

    with patch("app.main.boto3.client", return_value=mock_bedrock):
        resp = client.post("/agent/query", json={"prompt": "Check service health."})

    assert resp.status_code == 400


def test_query_agent_transport_error_returns_502():
    _reset_budget()
    mock_bedrock = MagicMock()
    mock_bedrock.converse.side_effect = EndpointConnectionError(
        endpoint_url="https://bedrock-runtime.us-east-1.amazonaws.com"
    )

    with patch("app.main.boto3.client", return_value=mock_bedrock):
        resp = client.post("/agent/query", json={"prompt": "Check service health."})

    assert resp.status_code == 502