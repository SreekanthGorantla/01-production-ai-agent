# Production AI Agent on Amazon EKS & Amazon Bedrock

A hardened, end-to-end DevSecOps reference implementation for deploying a restricted FastAPI operations assistant powered by **Amazon Bedrock (`amazon.nova-micro-v1:0`)** on **Amazon EKS (Kubernetes 1.33)**.

## Problem Solved

Deploying LLM-powered agents into cloud environments introduces risks that standard microservices do not face: prompt injection, SSRF and EC2 Instance Metadata Service (IMDS) credential theft, over-privileged IAM roles, runaway token costs, and unreviewed destructive infrastructure changes.

This project solves those challenges with defense-in-depth controls across application code, Kubernetes networking, AWS IAM, and CI/CD:
* **Application Guardrails:** Blocks prompt injection, private IP/IMDS probing, and non-allowlisted tool calls before requests reach the LLM.
* **Cost & Quota Governance:** Tracks token consumption with an 80% CloudWatch/SNS alert threshold, a 100% hard cutoff, and clean HTTP `429`/`403`/`502` Bedrock error handling.
* **Zero Static Credentials:** Uses **EKS Pod Identity** scoped strictly to `bedrock:InvokeModel` on `amazon.nova-micro-v1:0` and CloudWatch telemetry.
* **Strict Network Isolation:** Enforces Kubernetes `NetworkPolicy` via AWS VPC CNI to block egress to EC2 IMDS (`169.254.169.254`) and internal VPC CIDRs (`10.0.0.0/8`).
* **Automated DevSecOps Pipeline:** Runs unit tests, Bandit SAST, Trivy IaC/container scanning, Terraform provisioning, automated egress smoke tests, and a human-gated `terraform destroy` flow.

---

## Table of Contents

1. [Architecture Overview](#architecture-overview)
2. [Tech Stack & Tools](#tech-stack--tools)
3. [Prerequisites](#prerequisites)
4. [Project Folder Structure](#project-folder-structure)
5. [Setup & Deployment Instructions](#setup--deployment-instructions)
6. [Configuration & Environment Variables](#configuration--environment-variables)
7. [Testing & Verification](#testing--verification)
8. [Monitoring, Logging & Troubleshooting](#monitoring-logging--troubleshooting)
9. [Cleanup Steps (Return to $0 Compute Spend)](#cleanup-steps-return-to-0-compute-spend)
10. [Security & Cost Considerations](#security--cost-considerations)
11. [Future Improvements](#future-improvements)
12. [License & Contact](#license--contact)

---

## Architecture Overview

1. **CI/CD & Security Gates (Jenkins on EC2):** Jenkins pulls from GitHub, runs `pytest` and `bandit`, builds a non-root Python 3.12 container image, scans Kubernetes manifests and the image with `trivy` (`HIGH,CRITICAL` fail gate), and pauses for manual approval before provisioning or destroying AWS infrastructure.
2. **Infrastructure & Networking (Terraform):** Provisions a 2-AZ VPC (`10.0.0.0/16`) with public and private subnets, a single NAT Gateway for outbound Bedrock API traffic, an immutable Amazon ECR repository, KMS-encrypted EKS Secrets, an ACM TLS certificate validated via Route 53, and CloudWatch/SNS alerting.
3. **Runtime & Identity (Amazon EKS 1.33):** Runs two `ai-agent` replicas on AL2023 `t3.medium` managed nodes (IMDSv2 required, hop limit `1`). The `eks-pod-identity-agent` add-on exchanges the pod's `ai-agent-sa` ServiceAccount for temporary credentials scoped to Amazon Bedrock and CloudWatch.
4. **Defense-in-Depth Enforcement:** Requests pass through FastAPI input guardrails, the token budget gate, and allowlisted tool checks before calling the Amazon Bedrock Converse API. AWS VPC CNI enforces `default-deny-all` and `ai-agent-strict-policy` NetworkPolicies at the pod level.

```mermaid
flowchart TD
    Dev[Developer / Git Push] --> Jenkins[Jenkins EC2 Controller<br/>IAM Role: Jenkins-DevOps-Role]

    subgraph CI_CD [CI/CD & Security Gates]
        Jenkins --> SAST[Pytest + Bandit SAST]
        SAST --> Build[Docker Build<br/>Non-Root UID 10001]
        Build --> Trivy[Trivy Config & Image Scan<br/>HIGH/CRITICAL Gate]
        Trivy --> Gate{Manual Approval Gate<br/>Apply or Typed Destroy}
    end

    Gate -->|Apply| TF[Terraform Provisioning<br/>VPC, EKS 1.33, ECR, KMS, ACM, SNS]
    Gate -->|Push Image| ECR[(Amazon ECR<br/>Immutable + Scan on Push)]

    subgraph VPC [AWS VPC 10.0.0.0/16 - us-east-1]
        subgraph Public [Public Subnets 10.0.101.0/24, 10.0.102.0/24]
            NAT[NAT Gateway]
        end

        subgraph Private [Private Subnets 10.0.1.0/24, 10.0.2.0/24]
            subgraph EKS [Amazon EKS 1.33 - Namespace: ai-agent]
                Pod[FastAPI AI Agent Pods x2<br/>Guardrails + Token Budget + Tool Allowlist]
                NP[VPC CNI NetworkPolicy<br/>Blocks 169.254.169.254 & 10.0.0.0/8]
                PodID[EKS Pod Identity Agent<br/>SA: ai-agent-sa]
                Pod -.-> NP
                Pod --> PodID
            end
        end
    end

    ECR -->|Pull Image| Pod
    Pod -->|HTTPS via NAT| Bedrock[Amazon Bedrock Converse API<br/>amazon.nova-micro-v1:0]
    Pod -->|Audit Logs & Metrics| CW[Amazon CloudWatch<br/>80% Token Alarm]
    CW --> SNS[Amazon SNS Email Alert]
```

---

## Tech Stack & Tools

| Category | Technology / Service | Version / Details |
| :--- | :--- | :--- |
| **Cloud Provider** | AWS (`us-east-1`) | VPC, EKS, ECR, EC2, IAM, KMS, ACM, Route 53, CloudWatch, SNS |
| **AI / LLM** | Amazon Bedrock | `amazon.nova-micro-v1:0` via Converse API |
| **Orchestration** | Amazon EKS | Kubernetes `1.33`, AL2023 `t3.medium` nodes |
| **EKS Add-ons** | VPC CNI, Pod Identity, CoreDNS, kube-proxy | `vpc-cni` with `enableNetworkPolicy = "true"`, `eks-pod-identity-agent` |
| **Application** | Python, FastAPI, Pydantic, Uvicorn, Boto3 | Python `3.12-slim` (non-root UID `10001`) |
| **IaC** | Terraform | AWS Provider `6.x`, modular VPC & EKS modules |
| **CI/CD** | Jenkins | Declarative `Jenkinsfile` with parameterized `apply-and-deploy` / `destroy` |
| **Security & QA** | Pytest, Bandit, Trivy | Unit tests, Python SAST, K8s misconfig & CVE scanning |

---

## Prerequisites

1. **AWS Account & IAM Permissions:**
   * An AWS account with permissions to manage VPC, EKS, EC2, ECR, IAM, KMS, ACM, Route 53, CloudWatch, and SNS.
   * **Amazon Bedrock Model Access & Quotas:** Ensure `amazon.nova-micro-v1:0` is enabled in `us-east-1` and your account has non-zero token quotas (if newly created accounts default to `0` tokens/day, request a quota increase via AWS Service Quotas / AWS Support for Nova Micro).
   * A Route 53 public hosted zone for ACM certificate DNS validation.
2. **Jenkins Controller (for CI/CD deployment):**
   * An Ubuntu EC2 instance with Docker, Jenkins, Terraform, AWS CLI v2, and `kubectl` installed, attached to an IAM instance profile (e.g., `Jenkins-DevOps-Role`).
   * Restrict inbound TCP `8080` and `22` in the Jenkins Security Group to your IP (`<YOUR_PUBLIC_IP>/32`).
   * Store your EC2 SSH private key **outside** the Git repository (e.g., `~/.ssh/jenkins-devops-key.pem` with `chmod 400`).
3. **Local CLI Tools:**
   * `git`, `python3` (3.12+), `aws` CLI v2, `kubectl`, `terraform` (>= 1.6), and `docker`.

---

## Project Folder Structure

```text
01-production-ai-agent/
├── app/
│   ├── Dockerfile                 # Hardened non-root (UID 10001) Python 3.12-slim container
│   ├── main.py                    # FastAPI app (/health, /metrics/tokens, /agent/query) + Bedrock 429/403/502 handling
│   ├── requirements.txt           # Pinned Python dependencies (fastapi, uvicorn, boto3, pydantic, pytest)
│   └── security.py                # Input guardrails, TokenBudgetManager, allowlisted tool executor, audit logger
├── k8s/
│   ├── 00-namespace-rbac.yaml     # ai-agent namespace, ai-agent-sa ServiceAccount, least-privilege Role & RoleBinding
│   ├── 01-network-policy.yaml     # default-deny-all and ai-agent-strict-policy (blocks IMDS & private VPC egress)
│   └── 02-deployment-service.yaml # 2-replica hardened Deployment (probes, securityContext) and ClusterIP Service
├── scripts/                       # Helper automation and operational scripts
├── terraform/                     # IaC for VPC, EKS 1.33, Pod Identity IAM, ECR, KMS, ACM/Route53, CloudWatch/SNS
├── tests/
│   └── test_security.py           # Pytest suite verifying injection blocking, IMDS/CIDR blocking, tool allowlist, token budget
├── Jenkinsfile                    # 8-stage DevSecOps pipeline with manual deploy approval and typed destroy gate
└── README.md                      # Project documentation
```

---

## Setup & Deployment Instructions

### 1. Clone the Repository & Run Local Checks

```bash
git clone [https://github.com/SreekanthGorantla/01-production-ai-agent.git](https://github.com/SreekanthGorantla/01-production-ai-agent.git)
cd 01-production-ai-agent

python3 -m venv .venv
source .venv/bin/activate
pip install -r app/requirements.txt bandit

# Run security unit tests and SAST scan
PYTHONPATH=. pytest -v tests/
bandit -r app/ -ll
```

### 2. Verify Amazon Bedrock Access (Pre-Flight Check)

Before spinning up EKS, confirm your AWS account can invoke `amazon.nova-micro-v1:0` in `us-east-1`:

```bash
aws bedrock-runtime converse \
  --region us-east-1 \
  --model-id "amazon.nova-micro-v1:0" \
  --messages '[{"role":"user","content":[{"text":"Reply with OK"}]}]' \
  --no-cli-pager
```

Expected output: JSON containing `"text": "OK"` and a `usage` object.

### 3. Deploy via Jenkins CI/CD (Recommended)

1. **Start your Jenkins EC2 instance** (if stopped) and fetch its public IP:

```bash
aws ec2 start-instances --region us-east-1 --instance-ids <JENKINS_EC2_INSTANCE_ID> --no-cli-pager

aws ec2 describe-instances \
  --region us-east-1 \
  --instance-ids <JENKINS_EC2_INSTANCE_ID> \
  --query "Reservations[0].Instances[0].PublicIpAddress" \
  --output text
```

2. **Allow your current IP to reach Jenkins on port `8080`:**

```bash
MY_IP=$(curl -s [https://checkip.amazonaws.com](https://checkip.amazonaws.com))

aws ec2 authorize-security-group-ingress \
  --region us-east-1 \
  --group-name jenkins-devops-sg \
  --protocol tcp \
  --port 8080 \
  --cidr "${MY_IP}/32" \
  --no-cli-pager
```

3. **Run the pipeline:**
   * Open `http://<JENKINS_PUBLIC_IP>:8080` in your browser.
   * Select the `01-production-ai-agent` job and click **Build with Parameters**.
   * Set `PIPELINE_ACTION` to **`apply-and-deploy`** and click **Build**.
   * After Stages 1–3 pass (Pytest, Bandit, Trivy K8s & image scans, `terraform validate`), click **Approve & Deploy** at Stage 4.
   * Wait ~15–20 minutes for Terraform to provision the 67 AWS resources, push the image to ECR, roll out the EKS deployment, and run Stage 7 automated egress smoke tests.

### 4. Alternative: Manual Deployment Without Jenkins

```bash
# 1. Provision infrastructure
cd terraform
terraform init -input=false
terraform validate
terraform plan -out=tfplan
terraform apply -input=false tfplan

ECR_URL=$(terraform output -raw ecr_repository_url)
CLUSTER_NAME=$(terraform output -raw eks_cluster_name)
cd ..

# 2. Build, scan, and push container image
docker build -f app/Dockerfile -t ai-agent:local .
docker run --rm -v /var/run/docker.sock:/var/run/docker.sock \
  aquasec/trivy:latest image --severity HIGH,CRITICAL --ignore-unfixed --exit-code 1 ai-agent:local

aws ecr get-login-password --region us-east-1 | docker login --username AWS --password-stdin "$ECR_URL"
docker tag ai-agent:local "${ECR_URL}:manual-1"
docker push "${ECR_URL}:manual-1"

# 3. Deploy to EKS
aws eks update-kubeconfig --region us-east-1 --name "$CLUSTER_NAME"
kubectl apply -f k8s/00-namespace-rbac.yaml
kubectl apply -f k8s/01-network-policy.yaml
sed "s|__ECR_IMAGE__|${ECR_URL}:manual-1|g" k8s/02-deployment-service.yaml | kubectl apply -f -
kubectl rollout status deployment/ai-agent -n ai-agent --timeout=180s
```

---

## Configuration & Environment Variables

### Application Environment Variables (`app/main.py` & `k8s/02-deployment-service.yaml`)

| Variable | Default | Description |
| :--- | :--- | :--- |
| `BEDROCK_MODEL_ID` | `amazon.nova-micro-v1:0` | Amazon Bedrock foundation model ID invoked via Converse API |
| `MAX_OUTPUT_TOKENS` | `512` | Maximum output tokens per Bedrock inference request |
| `AWS_REGION` | `us-east-1` | AWS region for `bedrock-runtime` and CloudWatch clients |
| `TOKEN_BUDGET_LIMIT` | `100000` | Hard token ceiling enforced by `TokenBudgetManager` (returns HTTP `429` at 100%) |

### Pipeline & Infrastructure Parameters

| Parameter | Scope | Description |
| :--- | :--- | :--- |
| `PIPELINE_ACTION` | `Jenkinsfile` | `plan`, `apply-and-deploy`, or `destroy` |
| `CONFIRM_DESTROY` | `Jenkinsfile` | Interactive safety input; must equal `DESTROY <AWS_ACCOUNT_ID>` to execute teardown |
| `cluster_name` | `terraform/` | EKS cluster name (default: `ai-agent-eks`) |
| `domain_name` | `terraform/` | FQDN for ACM certificate & Route 53 validation (e.g., `agent.example.com`) |
| `alert_email` | `terraform/` | Email endpoint for SNS 80% token budget notifications (`<YOUR_EMAIL>`) |

---

## Testing & Verification

### 1. Configure `kubectl` Access

If you deployed via Jenkins, the EKS Access Entry is created for `Jenkins-DevOps-Role`. Grant your local/CloudShell IAM identity cluster access before running `kubectl`:

```bash
CALLER_ARN=$(aws sts get-caller-identity --query Arn --output text)

aws eks create-access-entry \
  --region us-east-1 \
  --cluster-name ai-agent-eks \
  --principal-arn "$CALLER_ARN" \
  --no-cli-pager

aws eks associate-access-policy \
  --region us-east-1 \
  --cluster-name ai-agent-eks \
  --principal-arn "$CALLER_ARN" \
  --policy-arn arn:aws:eks::aws:cluster-access-policy/AmazonEKSClusterAdminPolicy \
  --access-scope type=cluster \
  --no-cli-pager

aws eks update-kubeconfig --region us-east-1 --name ai-agent-eks
kubectl get pods -n ai-agent
```

### 2. Verify Live EKS Pod Identity → Amazon Bedrock Flow

```bash
POD=$(kubectl get pod -n ai-agent -l app=ai-agent -o jsonpath='{.items[0].metadata.name}')

kubectl exec -n ai-agent "$POD" -- python -c '
import json, urllib.request, urllib.error
req = urllib.request.Request(
    "[http://127.0.0.1:8000/agent/query](http://127.0.0.1:8000/agent/query)",
    data=json.dumps({"prompt": "Reply with OK if Bedrock is reachable."}).encode(),
    headers={"Content-Type": "application/json"},
)
try:
    print("STATUS 200:", urllib.request.urlopen(req, timeout=30).read().decode())
except urllib.error.HTTPError as e:
    print(f"STATUS {e.code}:", e.read().decode())
'
```

Expected response:
```json
{"response":"OK","token_budget":{"used_tokens":44,"limit":100000,"utilization_percent":0.04,"alert_triggered":false}}
```

### 3. Verify Security Controls & Egress Blocks

```bash
# Confirm /health, IMDS block (169.254.169.254), and private VPC block (10.0.1.1)
kubectl exec -n ai-agent "$POD" -- python -c '
import urllib.request, sys

assert urllib.request.urlopen("[http://127.0.0.1:8000/health](http://127.0.0.1:8000/health)", timeout=3).status == 200
print("PASS: /health endpoint is healthy")

for name, url in [
    ("EC2 IMDS", "[http://169.254.169.254/latest/meta-data/](http://169.254.169.254/latest/meta-data/)"),
    ("Private VPC", "[https://10.0.1.1](https://10.0.1.1)"),
]:
    try:
        urllib.request.urlopen(url, timeout=2)
        sys.exit(f"FAIL: {name} was reachable!")
    except Exception:
        print(f"PASS: {name} is blocked by NetworkPolicy")
'
```

---

## Monitoring, Logging & Troubleshooting

### Observability
* **Application & Audit Logs:** Inspect structured `AGENT_RESPONSE_SERVED` events and Bedrock `ClientError` warnings directly from pod logs:
  ```bash
  kubectl logs -n ai-agent "$POD" --tail=30
  ```
* **Token Utilization Endpoint:** Query `GET /metrics/tokens` inside the pod to check live `used_tokens`, `limit`, `utilization_percent`, and `alert_triggered`.
* **EKS Control Plane Logs:** `api`, `audit`, and `authenticator` logs are streamed to CloudWatch Log Group `/aws/eks/ai-agent-eks/cluster` (90-day retention).
* **Cost/Budget Alarm:** CloudWatch Alarm `ai-agent-eks-token-budget-80-percent` monitors `ProductionAIAgent/TokenBudgetUtilizationPercent >= 80` and notifies the SNS topic (`ai-agent-eks-alerts`).

### Troubleshooting Guide

| Symptom | Root Cause | Resolution |
| :--- | :--- | :--- |
| `kubectl` fails with `You must be logged in to the server` | Cluster was created by `Jenkins-DevOps-Role`; your local/CloudShell ARN has no EKS Access Entry | Run `aws eks create-access-entry` and `associate-access-policy` (see [Testing & Verification](#1-configure-kubectl-access)) |
| `/agent/query` returns `HTTP 429` | Bedrock `ThrottlingException` (account quota set to `0` or RPM/TPD limit hit) or local token budget reached `100%` | Check `/metrics/tokens` and verify Nova Micro quotas in AWS Service Quotas (`us-east-1`) |
| `/agent/query` returns `HTTP 403` | Either `execute_allowed_tool()` blocked an unapproved tool/argument, or Bedrock returned `AccessDeniedException` | Check `kubectl logs -n ai-agent "$POD"` and confirm `eks-pod-identity-agent` is `Running` in `kube-system` |
| Jenkins UI unreachable on port `8080` | Browser redirected to `https://`, EC2 public IP changed after restart, or Security Group blocks your IP | Use `http://`, verify `sudo systemctl status jenkins`, and update port `8080` ingress in `jenkins-devops-sg` |

---

## Cleanup Steps (Return to $0 Compute Spend)

Always tear down the EKS cluster and stop Jenkins after testing to eliminate ongoing hourly AWS charges.

### 1. Destroy Terraform Infrastructure via Jenkins
1. Open your Jenkins job → **Build with Parameters** → select **`destroy`** → click **Build**.
2. Wait for the **`Approve Destroy`** stage to generate `destroy.tfplan`.
3. Type **`DESTROY <AWS_ACCOUNT_ID>`** and click **Confirm Destroy**.
4. Confirm the `Destroy Infrastructure` stage finishes with all resources destroyed.

*(If running manually without Jenkins, run `terraform -chdir=terraform destroy`.)*

### 2. Stop the Jenkins EC2 Instance

```bash
aws ec2 stop-instances \
  --region us-east-1 \
  --instance-ids <JENKINS_EC2_INSTANCE_ID> \
  --no-cli-pager
```

### 3. Verify Zero Running Compute & NAT Resources

```bash
aws eks list-clusters --region us-east-1 --no-cli-pager
aws ec2 describe-nat-gateways \
  --region us-east-1 \
  --filter Name=state,Values=available \
  --query "NatGateways[].NatGatewayId" \
  --no-cli-pager
```

Both commands should return empty lists (`[]`).

---

## Security & Cost Considerations

### Security Controls Implemented
* **Container Hardening:** Non-root user (`appuser`, UID `10001`), slim base image patched via `apt-get upgrade`, immutable ECR image tags, and Trivy `HIGH,CRITICAL` failure gates.
* **Least-Privilege Identity:** EKS Pod Identity binds `ai-agent-sa` to an IAM role limited exclusively to `bedrock:InvokeModel` on `amazon.nova-micro-v1:0` and CloudWatch logging/metrics.
* **Node & Secret Protection:** Worker nodes enforce IMDSv2 (`http_tokens = "required"`, `http_put_response_hop_limit = 1`), and Kubernetes Secrets are envelope-encrypted using a dedicated AWS KMS CMK with automatic key rotation.
* **Zero-Trust Pod Networking:** `default-deny-all` + `ai-agent-strict-policy` block lateral movement to `10.0.0.0/8` and metadata probing to `169.254.169.254`.
* **Safe Destructive Ops:** `Jenkinsfile` requires an explicit typed `DESTROY <AWS_ACCOUNT_ID>` confirmation and executes a saved `destroy.tfplan`.

### Cost Profile
* **Active Testing Cost:** Running EKS (`~$0.10/hr`), a single NAT Gateway (`~$0.045/hr`), and two `t3.medium` nodes (`~$0.083/hr` combined) costs roughly **`~$0.23/hr`** while deployed. Amazon Nova Micro is pay-per-token (`~$0.035` per 1M input tokens), making smoke tests fractions of a cent.
* **Idle Cost:** Destroying the Terraform stack and stopping the Jenkins EC2 instance reduces ongoing compute and NAT spend to **`$0`** (only minimal S3 Terraform state / EBS volume storage applies).

---

## Future Improvements

* **Externalized Token Budget State:** Move `TokenBudgetManager` counters from in-memory pod state to Amazon ElastiCache (Redis) or DynamoDB for shared enforcement across replicas.
* **Public HTTPS Ingress + WAF:** Add AWS Load Balancer Controller, an ALB Ingress using the provisioned ACM certificate, and AWS WAFv2 rate limiting.
* **Multi-Provider LLM Abstraction:** Introduce a provider interface supporting mock/local providers for offline CI integration tests without AWS credentials.
* **GitOps & OIDC CI/CD:** Migrate from EC2-hosted Jenkins to GitHub Actions with IAM OIDC federation and ArgoCD for continuous Kubernetes reconciliation.
* **Automated Security Report Analysis:** Add a dedicated endpoint (e.g., `POST /security/trivy/analyze`) to summarize Trivy JSON scan findings via Bedrock.

---

## License & Contact

* **License:** This project is licensed under the [MIT License](LICENSE).
* **Author:** Sreekanth Gorantla
* **GitHub:** [https://github.com/SreekanthGorantla/01-production-ai-agent](https://github.com/SreekanthGorantla/01-production-ai-agent)