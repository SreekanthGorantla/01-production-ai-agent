# 01 - Production AI Agent on AWS EKS

A production-grade DevOps & AI Engineering portfolio project demonstrating how to move an AI Agent from a local proof-of-concept to an enterprise-ready AWS EKS deployment—complete with private VPC networking, auditable Kubernetes RBAC & AWS EKS Pod Identity, remote MCP/RAG integration, and full-stack observability.

---

## Project Roadmap & Status

- [x] **Phase 1: Repository, All-in-AWS Jenkins CI/CD Runner & Webhook Automation**
- [x] **Phase 2: Modern Infrastructure as Code (Terraform)** — Private VPC, NAT Gateway, Amazon EKS 1.33, EKS Pod Identity, Route 53 + ACM TLS, and Safe Parameterized CI/CD *(Plan Verified)*
- [ ] **Phase 3: Production AI Agent Application** — FastAPI Agent, Remote MCP & RAG, Kubernetes RBAC, and OpenTelemetry Observability

---

## Why This Architecture?

* **Zero Local Tool Bloat:** Write code in **VS Code** and push via **Git / GitHub Desktop**; an AWS EC2 Jenkins runner executes Terraform, Docker, and `kubectl` in the cloud.
* **Why Bootstrap Jenkins with Bash instead of Terraform?** Keeping the Jenkins runner outside the main Terraform state solves the "chicken-and-egg" problem and lets you safely run `terraform destroy` on your EKS cluster at the end of a practice session without deleting your Jenkins server or pipeline history.
* **Modern 2026/2027 Terraform Standards:** Uses **AWS Provider v6**, **VPC Module v6**, **EKS Module v21**, **EKS Pod Identity** (replacing legacy OIDC-based IRSA), and **native S3 state locking (`use_lockfile = true`)**—eliminating the need for a DynamoDB lock table.
* **Cost Guardrails:** Pushing to `main` defaults to `terraform plan` ($0 dry-run). Creating (`apply`) or tearing down (`destroy`) AWS infrastructure requires explicitly triggering **Build with Parameters** in Jenkins.

---

## Repository Structure

```text
01-production-ai-agent/
├── Jenkinsfile                     # Parameterized CI/CD pipeline (plan / apply / destroy)
├── README.md                       # Step-by-step setup and practice guide
├── .gitignore                      # Excludes Terraform state, secrets, and *.pem keys
├── scripts/
│   ├── jenkins-userdata.sh         # Auto-installs Java 21, Jenkins (2026 key), Docker, Terraform, AWS CLI v2, kubectl
│   └── launch-jenkins-ec2.sh       # Automates IAM Role, SG, Key Pair, and t3.medium EC2 provisioning
├── terraform/
│   ├── providers.tf                # AWS Provider v6 + Native S3 Backend (use_lockfile = true)
│   ├── variables.tf                # Region, cluster name, and Route 53 domain
│   ├── vpc.tf                      # Private/Public subnets across 2 AZs + single NAT Gateway
│   ├── eks.tf                      # EKS 1.33 cluster, managed node group, and Pod Identity add-on
│   ├── pod-identity.tf             # Least-privilege IAM Role bound to ai-agent:ai-agent-sa
│   ├── route53-acm.tf              # ACM TLS certificate for agent.<domain> with DNS validation
│   └── outputs.tf                  # VPC ID, Cluster Name, Pod Identity Role ARN, ACM Cert ARN
├── app/                            # (Phase 3) Python FastAPI AI Agent, MCP & RAG
├── k8s/                            # (Phase 3) ServiceAccounts, RBAC, Deployments, Ingress
└── tests/                          # (Phase 3) Automated unit & integration tests
```

---

## Phase 1: All-in-AWS Jenkins Runner Setup

### 1. Launch the Jenkins EC2 Instance (AWS CloudShell)
```bash
git clone [https://github.com/SreekanthGorantla/01-production-ai-agent.git](https://github.com/SreekanthGorantla/01-production-ai-agent.git)
cd 01-production-ai-agent
bash scripts/launch-jenkins-ec2.sh
```
* Automatically provisions the `Jenkins-DevOps-Role` IAM Instance Profile, `jenkins-devops-sg` (ports `22` and `8080`), SSH key pair (`jenkins-devops-key.pem`), and an Ubuntu 24.04 `t3.medium` instance bootstrapped with `scripts/jenkins-userdata.sh`.

### 2. Unlock Jenkins & Connect GitHub Webhook
1. Wait ~3 minutes, then fetch the initial admin password in CloudShell:
   ```bash
   ssh -i jenkins-devops-key.pem -o StrictHostKeyChecking=no ubuntu@<PUBLIC_IP> \
     "sudo cat /var/lib/jenkins/secrets/initialAdminPassword"
   ```
2. Open `http://<PUBLIC_IP>:8080`, unlock Jenkins, install suggested plugins, and create your admin user.
3. Create a Pipeline job named `01-production-ai-agent` pointing to this repository (`*/main`, `Jenkinsfile`) with **GitHub hook trigger for GITScm polling** enabled.
4. Add a GitHub Webhook (`Settings → Webhooks`) pointing to `http://<PUBLIC_IP>:8080/github-webhook/` (`application/json`, push events).

---

## Phase 2: Terraform Remote State & Infrastructure Pipeline

### 1. Create the Versioned S3 State Bucket (One-Time in AWS CloudShell)
Because Terraform uses native S3 locking (`use_lockfile = true`), no DynamoDB table is required.
```bash
export AWS_REGION=us-east-1
export TF_STATE_BUCKET="ai-agent-tfstate-<YOUR-ACCOUNT-ID>-us-east-1"

aws s3api create-bucket --bucket "$TF_STATE_BUCKET" --region "$AWS_REGION"
aws s3api put-bucket-versioning --bucket "$TF_STATE_BUCKET" --versioning-configuration Status=Enabled
```
Update `bucket` in `terraform/providers.tf` and `domain_name` in `terraform/variables.tf` to match your AWS account and Route 53 hosted zone.

### 2. Running the Pipeline Safely
* **On Git Push (Default):** Runs `terraform init`, `terraform validate`, and `terraform plan` ($0 dry-run).
* **Provision Infrastructure:** In Jenkins, click **Build with Parameters** → `TF_ACTION = apply`.
* **Tear Down Infrastructure:** In Jenkins, click **Build with Parameters** → `TF_ACTION = destroy`.

---

## Daily AWS Cost Management (Stop vs. Terminate)

> **Important:** Always **Stop** the Jenkins EC2 instance when finished—never **Terminate** it.

**Stop before ending your session (AWS CloudShell):**
```bash
aws ec2 stop-instances --instance-ids $(aws ec2 describe-instances \
  --filters "Name=tag:Name,Values=jenkins-devops-2027" "Name=instance-state-name,Values=running" \
  --query "Reservations[].Instances[].InstanceId" --output text)
```

**Start for your next session & print the new Public IP (AWS CloudShell):**
```bash
ID=$(aws ec2 describe-instances \
  --filters "Name=tag:Name,Values=jenkins-devops-2027" "Name=instance-state-name,Values=stopped" \
  --query "Reservations[].Instances[].InstanceId" --output text)
aws ec2 start-instances --instance-ids "$ID" && aws ec2 wait instance-running --instance-ids "$ID"
aws ec2 describe-instances --instance-ids "$ID" \
  --query "Reservations[0].Instances[0].PublicIpAddress" --output text
```
*(After starting, open `http://<NEW_PUBLIC_IP>:8080` and update the GitHub Webhook Payload URL with the new IP.)*
