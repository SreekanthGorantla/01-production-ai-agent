output "vpc_id" {
  value = module.vpc.vpc_id
}

output "eks_cluster_name" {
  value = module.eks.cluster_name
}

output "ai_agent_pod_identity_role_arn" {
  value = aws_iam_role.ai_agent_role.arn
}

output "acm_certificate_arn" {
  value = aws_acm_certificate.agent_cert.arn
}

output "ecr_repository_url" {
  value = aws_ecr_repository.ai_agent.repository_url
}

output "sns_topic_arn" {
  value = aws_sns_topic.agent_alerts.arn
}

output "token_budget_table_name" {
  description = "DynamoDB table for shared token budget tracking."
  value       = aws_dynamodb_table.token_budget.name
}
