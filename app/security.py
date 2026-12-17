import json
import logging
import os
import re
import threading
from typing import Any, Callable, Dict

import boto3
from pydantic import BaseModel, Field

logger = logging.getLogger("ai_agent.security")
logging.basicConfig(level=logging.INFO, format="%(message)s")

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
            raise ValueError("Request blocked by security policy (malpractice or restricted target detected).")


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
    def __init__(self) -> None:
        self.limit = int(os.getenv("TOKEN_BUDGET_LIMIT", "100000"))
        self.alert_threshold = float(os.getenv("TOKEN_ALERT_THRESHOLD", "0.80"))
        self.used_tokens = 0
        self.alert_triggered = False
        self._lock = threading.Lock()
        self._cw = None

    def _publish_cloudwatch_metric(self, utilization_pct: float) -> None:
        if os.getenv("DISABLE_CLOUDWATCH", "false").lower() == "true":
            return
        try:
            if self._cw is None:
                self._cw = boto3.client("cloudwatch", region_name=os.getenv("AWS_REGION", "us-east-1"))
            self._cw.put_metric_data(
                Namespace="ProductionAIAgent",
                MetricData=[
                    {
                        "MetricName": "TokenBudgetUtilizationPercent",
                        "Value": utilization_pct,
                        "Unit": "Percent",
                    }
                ],
            )
        except Exception as exc:
            logger.warning(json.dumps({"event": "CLOUDWATCH_METRIC_FAILED", "error": str(exc)}))

    def check_before_call(self) -> None:
        with self._lock:
            if self.used_tokens >= self.limit:
                audit_log("TOKEN_BUDGET_EXCEEDED", {"used": self.used_tokens, "limit": self.limit})
                raise RuntimeError("Token budget exhausted (100% limit reached). Requests halted.")

    def record_usage(self, input_tokens: int, output_tokens: int) -> Dict[str, Any]:
        with self._lock:
            self.used_tokens += input_tokens + output_tokens
            utilization = self.used_tokens / self.limit
            utilization_pct = round(utilization * 100, 2)

            if utilization >= self.alert_threshold and not self.alert_triggered:
                self.alert_triggered = True
                audit_log(
                    "TOKEN_BUDGET_ALERT_80_PERCENT",
                    {
                        "severity": "WARNING",
                        "used_tokens": self.used_tokens,
                        "limit": self.limit,
                        "utilization_percent": utilization_pct,
                        "message": "AI Agent has reached 80% of its configured token budget.",
                    },
                )
                self._publish_cloudwatch_metric(utilization_pct)

            return {
                "used_tokens": self.used_tokens,
                "limit": self.limit,
                "utilization_percent": utilization_pct,
                "alert_triggered": self.alert_triggered,
            }


def audit_log(event: str, details: Dict[str, Any]) -> None:
    logger.info(json.dumps({"event": event, **details}))