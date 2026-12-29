resource "aws_sns_topic" "agent_alerts" {
  name = "${var.cluster_name}-alerts"
}

resource "aws_sns_topic_subscription" "email_alert" {
  topic_arn = aws_sns_topic.agent_alerts.arn
  protocol  = "email"
  endpoint  = var.alert_email
}

resource "aws_sns_topic" "agent_alerts" {
  name              = "${var.cluster_name}-alerts"
  kms_master_key_id = "alias/aws/sns"
}

resource "aws_cloudwatch_metric_alarm" "token_budget_80_pct" {
  alarm_name          = "${var.cluster_name}-token-budget-80-percent"
  comparison_operator = "GreaterThanOrEqualToThreshold"
  evaluation_periods  = 1
  metric_name         = "TokenBudgetUtilizationPercent"
  namespace           = "ProductionAIAgent"
  period              = 60
  statistic           = "Maximum"
  threshold           = 80
  alarm_description   = "Triggered when the Production AI Agent reaches 80% of its configured token budget."
  alarm_actions       = [aws_sns_topic.agent_alerts.arn]
  treat_missing_data  = "notBreaching"
}

resource "aws_cloudwatch_log_group" "ai_agent_app" {
  name              = "/aws/eks/${var.cluster_name}/ai-agent-app"
  retention_in_days = 30
}

resource "aws_dynamodb_table" "token_budget" {
  name                        = "${var.cluster_name}-token-budget"
  billing_mode                = "PAY_PER_REQUEST"
  hash_key                    = "budget_key"
  deletion_protection_enabled = false

  attribute {
    name = "budget_key"
    type = "S"
  }

  server_side_encryption {
    enabled = true
  }

  point_in_time_recovery {
    enabled = true
  }
}

resource "aws_budgets_budget" "monthly_cost" {
  name         = "${var.cluster_name}-monthly-budget"
  budget_type  = "COST"
  limit_amount = var.monthly_budget_limit_usd
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 80
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = [var.alert_email]
  }

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 100
    threshold_type             = "PERCENTAGE"
    notification_type          = "FORECASTED"
    subscriber_email_addresses = [var.alert_email]
  }
}