# 01 - Production AI Agent on AWS EKS
# 01 - Production AI Agent on AWS EKS

A production-grade DevOps & AI Engineering portfolio project demonstrating how to move an AI Agent from a local proof-of-concept to an enterprise-ready AWS EKS deployment—complete with private VPC networking, auditable Kubernetes RBAC & AWS IRSA identities, remote MCP/RAG integration, and full-stack observability.

---

## Project Roadmap & Status

- [x] **Phase 1: Repository, All-in-AWS Jenkins CI/CD Runner & Webhook Automation** *(Current)*
- [ ] **Phase 2: Infrastructure as Code (Terraform)** — Private VPC, NAT Gateway, Amazon EKS, IRSA, and Route 53 + ACM TLS
- [ ] **Phase 3: Production AI Agent Application** — FastAPI Agent, Remote MCP & RAG, Kubernetes RBAC, and OpenTelemetry Observability

---

## Why This Architecture?

Before provisioning Amazon EKS, this project uses an **All-in-AWS CI/CD Runner** approach:
* **Zero Local Tool Bloat:** You do not need to install Terraform, Docker, `kubectl`, or AWS CLI on your laptop. You only write code in **VS Code** and push via **Git / GitHub Desktop**; an AWS EC2 Jenkins server executes every build, scan, and deployment.
* **Why Bootstrap Jenkins with Bash instead of Terraform?** Keeping the Jenkins runner outside the main Terraform state solves the "chicken-and-egg" problem and lets you safely run `terraform destroy` on your EKS cluster at the end of a practice session without accidentally deleting your Jenkins server or pipeline history.
* **Why `t3.medium` (4 GB RAM)?** Jenkins (JVM) + Docker builds + Terraform plans will quickly trigger Out-Of-Memory (OOM) freezes on a `t3.micro` (1 GB RAM). A `t3.medium` runs smoothly at ~$0.04/hr and can be stopped whenever you are not actively practicing.

---

## Prerequisites

* An **AWS Account** (with permissions to create IAM Roles, EC2 instances, VPCs, and EKS clusters)
* A **GitHub Account**
* **Visual Studio Code** and **Git** (or **GitHub Desktop**) installed locally

---

## Repository Structure

```text
01-production-ai-agent/
├── Jenkinsfile                     # Automated CI/CD pipeline definition
├── README.md                       # Step-by-step setup and practice guide
├── .gitignore                      # Excludes Terraform state, secrets, and *.pem keys
├── scripts/
│   ├── jenkins-userdata.sh         # Auto-installs Jenkins, Docker, Terraform, AWS CLI v2, kubectl
│   └── launch-jenkins-ec2.sh       # Automates IAM Role, SG, Key Pair, and EC2 provisioning
├── terraform/                      # (Phase 2) VPC, EKS, IRSA, Route 53 & ACM modules
├── app/                            # (Phase 3) Python FastAPI AI Agent, MCP & RAG
├── k8s/                            # (Phase 3) ServiceAccounts, RBAC, Deployments, Ingress
└── tests/                          # (Phase 3) Automated unit & integration tests
```

---

## Phase 1: Step-by-Step Environment Setup

### Step 1: Fork & Clone the Repository Locally

**What to execute:**
```bash
git clone [https://github.com/SreekanthGorantla/01-production-ai-agent.git](https://github.com/SreekanthGorantla/01-production-ai-agent.git)
cd 01-production-ai-agent
code .
```

**Why you need this:**
* Gives you a local workspace in VS Code to edit Terraform, Kubernetes, and application files.
* Ensures `.gitignore` is active right away so sensitive files (`*.pem`, `*.tfstate`, `.env`) are never accidentally committed to GitHub.

> **Windows Git Note:** If you see a TLS verification warning when pushing from Git Bash, re-enable SSL verification with `git config --global http.sslVerify true`.

---

### Step 2: Launch the All-in-AWS Jenkins Server (via AWS CloudShell)

Instead of configuring local AWS keys on your laptop, run the automated provisioning script directly inside **AWS CloudShell** (the browser-based terminal in the top-right bar of the AWS Console).

**What to execute in AWS CloudShell:**
```bash
git clone [https://github.com/SreekanthGorantla/01-production-ai-agent.git](https://github.com/SreekanthGorantla/01-production-ai-agent.git)
cd 01-production-ai-agent
bash scripts/launch-jenkins-ec2.sh
```

**Why you need this:**
* `launch-jenkins-ec2.sh` uses your active CloudShell AWS session to automatically create:
  1. An **IAM Role & Instance Profile** (`Jenkins-DevOps-Role`) so Jenkins authenticates to AWS without hardcoded Access Keys.
  2. A **Security Group** (`jenkins-devops-sg`) opening ports `22` (SSH) and `8080` (Jenkins UI / GitHub Webhooks).
  3. An **SSH Key Pair** (`jenkins-devops-key.pem`) saved locally in CloudShell.
  4. An **Ubuntu 24.04 `t3.medium` EC2 instance** bootstrapped with `scripts/jenkins-userdata.sh`.
* **Do not run `jenkins-userdata.sh` manually**—AWS passes it to the EC2 instance to automatically install Java 17, Jenkins, Docker, Terraform, AWS CLI v2, and `kubectl` on first boot.

---

### Step 3: Unlock Jenkins & Verify Installation

Wait **~3 minutes** after the instance enters the `running` state so the User Data installation script can complete.

**What to execute in AWS CloudShell (replace `<PUBLIC_IP>` with the IP printed in Step 2):**
```bash
ssh -i jenkins-devops-key.pem -o StrictHostKeyChecking=no ubuntu@<PUBLIC_IP> \
  "sudo cat /var/lib/jenkins/secrets/initialAdminPassword"
```

**Why you need this:**
* Jenkins locks its web interface on first boot for security and writes a one-time 32-character admin password to `/var/lib/jenkins/secrets/initialAdminPassword`.
* Open `http://<PUBLIC_IP>:8080` in your browser, paste the password, select **Install suggested plugins**, and create your admin user.

---

### Step 4: Create the Jenkins Pipeline & Connect the GitHub Webhook

**What to execute in the Jenkins UI (`http://<PUBLIC_IP>:8080`):**
1. Click **New Item** → Name it `01-production-ai-agent` → Select **Pipeline** → Click **OK**.
2. Under **Triggers**, check **GitHub hook trigger for GITScm polling**.
3. Under **Pipeline**:
   * **Definition:** `Pipeline script from SCM`
   * **SCM:** `Git`
   * **Repository URL:** `https://github.com/SreekanthGorantla/01-production-ai-agent.git`
   * **Branch Specifier:** `*/main`
   * **Script Path:** `Jenkinsfile`
4. Click **Save**, then click **Build Now**.

**What to execute in GitHub (`Settings → Webhooks → Add webhook`):**
* **Payload URL:** `http://<PUBLIC_IP>:8080/github-webhook/` *(trailing slash required)*
* **Content type:** `application/json`
* **Events:** `Just the push event`

**Why you need this:**
* The starter `Jenkinsfile` runs a **Verify DevOps Toolchain** stage confirming that `git`, `aws`, `terraform`, `docker`, `kubectl`, and your EC2 IAM Role (`aws sts get-caller-identity`) are all working before we deploy cloud infrastructure.
* The GitHub webhook ensures that every future `git push` from VS Code / GitHub Desktop automatically triggers a Jenkins pipeline run.

---

### Step 5: Daily AWS Cost Management (Stop vs. Terminate)

> **Important:** Always **Stop** the EC2 instance when you finish practicing—**never Terminate it**. Terminating permanently deletes the server and wipes your Jenkins configuration.

**Stop the Jenkins server before ending your session (AWS CloudShell):**
```bash
aws ec2 stop-instances --instance-ids $(aws ec2 describe-instances \
  --filters "Name=tag:Name,Values=jenkins-devops-2027" "Name=instance-state-name,Values=running" \
  --query "Reservations[].Instances[].InstanceId" --output text)
```

**Start the Jenkins server for your next session & print the new Public IP (AWS CloudShell):**
```bash
ID=$(aws ec2 describe-instances \
  --filters "Name=tag:Name,Values=jenkins-devops-2027" "Name=instance-state-name,Values=stopped" \
  --query "Reservations[].Instances[].InstanceId" --output text)
aws ec2 start-instances --instance-ids "$ID" && aws ec2 wait instance-running --instance-ids "$ID"
aws ec2 describe-instances --instance-ids "$ID" \
  --query "Reservations[0].Instances[0].PublicIpAddress" --output text
```

**Why you need this:**
* Stopping the instance pauses hourly EC2 compute billing (~$0/hr while stopped) while preserving all installed tools, plugins, and build history on the EBS volume.
* Because AWS assigns a new Public IP on restart, the second command prints your updated IP so you can immediately open `http://<NEW_PUBLIC_IP>:8080` and update your GitHub webhook URL.
