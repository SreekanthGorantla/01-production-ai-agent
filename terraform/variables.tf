variable "aws_region" {
  type    = string
  default = "us-east-1"
}

variable "cluster_name" {
  type    = string
  default = "ai-agent-eks"
}

variable "domain_name" {
  type        = string
  description = "Root domain hosted in Route 53 (e.g., example.com)"
  default     = "sreeaws.shop"
}

variable "alert_email" {
  type        = string
  description = "Email address for 80% token budget and Jenkins pipeline alerts"
  default     = "kanthisri1985@gmail.com"
}

variable "eks_public_access_cidrs" {
  description = "CIDR blocks allowed to reach the EKS public API endpoint (injected dynamically by Jenkins)."
  type        = list(string)
  default     = []
}

variable "operator_principal_arns" {
  description = "Optional list of human operator IAM role/user ARNs granted EKS Cluster Admin access."
  type        = list(string)
  default     = []
}

variable "monthly_budget_limit_usd" {
  description = "Monthly AWS cost budget alert threshold in USD."
  type        = string
  default     = "15"
}