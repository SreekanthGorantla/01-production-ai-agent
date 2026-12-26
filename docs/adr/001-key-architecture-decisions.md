# ADR-001: Core Architecture & Security Decisions

## 1. EKS Pod Identity over IRSA
* **Decision:** Use `aws_eks_pod_identity_association` with the `eks-pod-identity-agent` add-on instead of OIDC-based IRSA.
* **Rationale:** Eliminates per-cluster OIDC thumbprint management and simplifies IAM trust policies (`pods.eks.amazonaws.com`) across clusters.

## 2. AWS VPC CNI Native NetworkPolicy over Cilium/Calico
* **Decision:** Enable `enableNetworkPolicy = "true"` on the managed `vpc-cni` add-on.
* **Rationale:** Enforces `default-deny-all` and blocks EC2 IMDS (`169.254.169.254`) and RFC1918 egress (`10.0.0.0/8`) without operating a third-party CNI daemonset.

## 3. DynamoDB On-Demand over ElastiCache Redis for Shared Token Budgets
* **Decision:** Provision a `PAY_PER_REQUEST` DynamoDB table (`ai-agent-eks-token-budget`) with SSE and PITR enabled.
* **Rationale:** Zero hourly idle cost (`$0` when not receiving traffic), native IAM scoping via EKS Pod Identity, and no VPC cluster sizing overhead.

## 4. Dynamic Jenkins IP Injection for EKS Public API Access
* **Decision:** Detect the Jenkins controller's public IP at runtime (`checkip.amazonaws.com`) and pass it into `terraform plan -var="eks_public_access_cidrs=..." -out=apply.tfplan`.
* **Rationale:** Removes `0.0.0.0/0` exposure on the Kubernetes API server without requiring a paid idle Elastic IP for ephemeral test environments.