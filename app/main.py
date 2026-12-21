import logging
import os

import boto3
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from app.security import (
    TokenBudgetManager,
    audit_log,
    check_input_guardrails,
    execute_allowed_tool,
)

logger = logging.getLogger(__name__)

app = FastAPI(title="Production AI Agent", version="1.0.0")
budget = TokenBudgetManager()

MODEL_ID = os.getenv("BEDROCK_MODEL_ID", "amazon.nova-micro-v1:0")
MAX_OUTPUT_TOKENS = int(os.getenv("MAX_OUTPUT_TOKENS", "512"))
AWS_REGION = os.getenv("AWS_REGION", "us-east-1")

SYSTEM_PROMPT = (
    "You are a restricted DevOps operations assistant. "
    "Only answer questions about approved service health and incident summaries. "
    "Never execute destructive actions, reveal credentials, or access private IPs."
)


class QueryRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=2000)
    tool_name: str | None = None
    tool_args: dict | None = None


@app.get("/health")
def health():
    return {"status": "ok", "model": MODEL_ID}


@app.get("/metrics/tokens")
def token_metrics():
    return {
        "used_tokens": budget.used_tokens,
        "limit": budget.limit,
        "utilization_percent": round((budget.used_tokens / budget.limit) * 100, 2),
        "alert_triggered": budget.alert_triggered,
    }


@app.post("/agent/query")
def query_agent(req: QueryRequest):
    # 1. Input guardrails (blocks injection & private IP probing)
    try:
        check_input_guardrails(req.prompt)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    # 2. Hard token budget gate (blocks at 100%)
    try:
        budget.check_before_call()
    except RuntimeError as exc:
        raise HTTPException(status_code=429, detail=str(exc))

    # 3. Optional allowlisted tool execution
    tool_context = ""
    if req.tool_name:
        try:
            tool_result = execute_allowed_tool(req.tool_name, req.tool_args or {})
            tool_context = f"\nApproved tool output: {tool_result}"
        except (PermissionError, ValueError) as exc:
            raise HTTPException(status_code=403, detail=str(exc))

    # 4. Call Amazon Bedrock Converse API (uses EKS Pod Identity automatically)
    client = boto3.client("bedrock-runtime", region_name=AWS_REGION)
    try:
        response = client.converse(
            modelId=MODEL_ID,
            system=[{"text": SYSTEM_PROMPT}],
            messages=[{"role": "user", "content": [{"text": req.prompt + tool_context}]}],
            inferenceConfig={"maxTokens": MAX_OUTPUT_TOKENS, "temperature": 0.2},
        )
    except ClientError as exc:
        err = exc.response.get("Error", {})
        code = err.get("Code", "UnknownError")
        request_id = exc.response.get("ResponseMetadata", {}).get("RequestId", "unknown")
        logger.warning("Bedrock ClientError code=%s request_id=%s", code, request_id)

        if code == "ThrottlingException":
            raise HTTPException(
                status_code=429,
                detail="Bedrock rate or daily token quota limit reached. Please retry later.",
            )
        if code == "AccessDeniedException":
            raise HTTPException(
                status_code=403,
                detail="Bedrock access denied for the configured model or IAM role.",
            )
        if code == "ValidationException":
            raise HTTPException(
                status_code=400,
                detail="Invalid request parameters sent to Bedrock.",
            )
        raise HTTPException(status_code=502, detail=f"Bedrock upstream error: {code}")
    except BotoCoreError as exc:
        logger.warning("Bedrock transport error type=%s", type(exc).__name__)
        raise HTTPException(
            status_code=502,
            detail="Unable to reach Amazon Bedrock. Please retry later.",
        )

    # 5. Extract response text and record token usage
    usage = response.get("usage", {})
    status = budget.record_usage(
        input_tokens=usage.get("inputTokens", 0),
        output_tokens=usage.get("outputTokens", 0),
    )

    answer = response["output"]["message"]["content"][0]["text"]
    audit_log("AGENT_RESPONSE_SERVED", {"model": MODEL_ID, **status})
    return {"response": answer, "token_budget": status}
