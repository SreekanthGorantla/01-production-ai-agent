resource "aws_sns_topic" "agent_alerts" {
  name = "${var.cluster_name}-alerts"
}

resource "aws_sns_topic_subscription" "email_alert" {
  topic_arn = aws_sns_topic.agent_alerts.arn
  protocol  = "email"
  endpoint  = var.alert_email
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