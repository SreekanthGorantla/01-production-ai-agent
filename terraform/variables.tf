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