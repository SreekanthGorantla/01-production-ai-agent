resource "aws_iam_role" "ai_agent_role" {
  name = "${var.cluster_name}-agent-pod-identity-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Principal = {
          Service = "pods.eks.amazonaws.com"
        }
        Action = ["sts:AssumeRole", "sts:TagSession"]
      }
    ]
  })
}

resource "aws_iam_role_policy" "ai_agent_policy" {
  name = "${var.cluster_name}-agent-policy"
  role = aws_iam_role.ai_agent_role.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "BedrockNovaMicroOnly"
        Effect   = "Allow"
        Action   = ["bedrock:InvokeModel"]
        Resource = "arn:aws:bedrock:${var.aws_region}::foundation-model/amazon.nova-micro-v1:0"
      },
      {
        Sid      = "CloudWatchAuditAndTokenAlerts"
        Effect   = "Allow"
        Action   = ["cloudwatch:PutMetricData", "logs:CreateLogStream", "logs:PutLogEvents"]
        Resource = "*"
      }
    ]
  })
}

resource "aws_eks_pod_identity_association" "ai_agent" {
  cluster_name    = module.eks.cluster_name
  namespace       = "ai-agent"
  service_account = "ai-agent-sa"
  role_arn        = aws_iam_role.ai_agent_role.arn
}