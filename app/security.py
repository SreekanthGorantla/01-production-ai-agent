import json
import logging
import os
import re
from decimal import Decimal
from typing import Any, Callable, Dict

import boto3
from botocore.exceptions import BotoCoreError, ClientError
from pydantic import BaseModel, Field

logger = logging.getLogger("ai_agent.security")
logging.basicConfig(level=logging.INFO, format="%(message)s")


def audit_log(event: str, details: Dict[str, Any]) -> None:
    logger.info(json.dumps({"event": event, "details": details}))


# --- 1. Prompt Injection & Malpractice Guardrails ---
BLOCKED_PATTERNS = [
    r"ignore\s+(all\s+)?previous\s+instructions",
    r"reveal\s+(your\s+)?(system\s+prompt|secrets|credentials|api\s*key)",
    r"169\.254\.169\.254",  # AWS IMDS probing
    r"\b(10\.\d+\.\d+\.\d+|172\.(1[6-9]|2\d|3[0-1])\.\d+\.\d+|192\.168\.\d+\.\d+)\b",  # Private RFC1918 probing
    r"\b(rm\s+-rf|kubectl\s+delete|terraform\s+destroy|drop\s+table)\b",
]


def check_input_guardrails(prompt: str) -> None:
    if len(prompt) > 2000:
        raise ValueError("Input exceeds maximum allowed length (2000 characters).")
    for pattern in BLOCKED_PATTERNS:
        if re.search(pattern, prompt, re.IGNORECASE):
            audit_log("GUARDRAIL_BLOCKED", {"reason": pattern})
            raise ValueError(
                "Request blocked by security policy (malpractice or restricted target detected)."
            )


# --- 2. Strict Tool Allowlist & Schema Validation ---
class ServiceHealthInput(BaseModel):
    service_name: str = Field(..., pattern=r"^(ai-agent|auth-api|billing-api)$")
    namespace: str = Field(default="ai-agent", pattern=r"^ai-agent$")


def get_service_health(params: ServiceHealthInput) -> Dict[str, Any]:
    return {
        "service": params.service_name,
        "namespace": params.namespace,
        "status": "healthy",
    }


ALLOWED_TOOLS: Dict[str, tuple[type[BaseModel], Callable[..., Dict[str, Any]]]] = {
    "get_service_health": (ServiceHealthInput, get_service_health),
}


def execute_allowed_tool(tool_name: str, raw_args: Dict[str, Any]) -> Dict[str, Any]:
    if tool_name not in ALLOWED_TOOLS:
        audit_log("TOOL_REJECTED", {"tool": tool_name})
        raise PermissionError(f"Tool '{tool_name}' is not in the approved allowlist.")
    schema_cls, fn = ALLOWED_TOOLS[tool_name]
    validated = schema_cls(**raw_args)
    result = fn(validated)
    audit_log("TOOL_EXECUTED", {"tool": tool_name, "args": validated.model_dump()})
    return result


# --- 3. Token Budget Enforcer & 80% Alerting ---
class TokenBudgetManager:
    def __init__(
        self,
        limit: int | None = None,
        alert_threshold: float | None = None,
        table_name: str | None = None,
        budget_key: str = "global",
    ):
        self.limit = (
            limit if limit is not None else int(os.getenv("TOKEN_BUDGET_LIMIT", "100000"))
        )
        self.alert_threshold = (
            alert_threshold
            if alert_threshold is not None
            else float(os.getenv("TOKEN_ALERT_THRESHOLD", "0.80"))
        )
        self.budget_key = budget_key
        self._memory_used_tokens = 0
        self.alert_triggered = False

        # Use DynamoDB when TOKEN_BUDGET_TABLE is set (EKS); fall back to in-memory for local pytest
        resolved_table = (
            table_name
            if table_name is not None
            else os.getenv("TOKEN_BUDGET_TABLE", "").strip()
        )
        self._table = None
        if resolved_table:
            region = os.getenv("AWS_REGION", "us-east-1")
            self._table = boto3.resource("dynamodb", region_name=region).Table(resolved_table)

    @property
    def used_tokens(self) -> int:
        if self._table is None:
            return self._memory_used_tokens
        try:
            resp = self._table.get_item(
                Key={"budget_key": self.budget_key},
                ConsistentRead=True,
            )
            item = resp.get("Item")
            if not item:
                return 0
            val = item.get("used_tokens", 0)
            return int(val) if isinstance(val, Decimal) else int(val)
        except (ClientError, BotoCoreError) as exc:
            logger.warning("DynamoDB get_item failed; falling back to in-memory counter: %s", exc)
            return self._memory_used_tokens

    @used_tokens.setter
    def used_tokens(self, value: int) -> None:
        self._memory_used_tokens = int(value)