# Operational Runbooks — Production AI Agent

## 1. Bedrock `HTTP 429` Throttling / Quota Exhaustion
**Symptoms:** `/agent/query` returns `429 Too Many Requests`; pod logs show `Bedrock ClientError code=ThrottlingException` or `token_budget.utilization_percent == 100`.

**Triage & Resolution:**
1. Check whether the block is local token governance or upstream AWS Bedrock:
   ```bash
   POD=$(kubectl get pod -n ai-agent -l app=ai-agent -o jsonpath='{.items[0].metadata.name}')
   kubectl exec -n ai-agent "$POD" -- python -c "import urllib.request; print(urllib.request.urlopen('[http://127.0.0.1:8000/metrics/tokens').read().decode](http://127.0.0.1:8000/metrics/tokens').read().decode)())"
   kubectl logs -n ai-agent "$POD" --tail=50 | grep -E "Bedrock|TOKEN_BUDGET"
   ```
2. **If local budget reached 100%:** Confirm traffic is legitimate, then increase `TOKEN_BUDGET_LIMIT` in `k8s/02-deployment-service.yaml` (or reset the counter in DynamoDB once externalized) and redeploy.
3. **If upstream `ThrottlingException`:** Check AWS Service Quotas for `amazon.nova-micro-v1:0` (`L-D2912E70`) in `us-east-1` and request a quota increase if sustained traffic exceeds TPM/TPD limits.

---

## 2. Pod `CrashLoopBackOff` or Failed Readiness Probes
**Symptoms:** `kubectl get pods -n ai-agent` shows `0/1 Running`, `CrashLoopBackOff`, or `ImagePullBackOff`.

**Triage & Resolution:**
1. Inspect pod events and container exit reason:
   ```bash
   kubectl describe pod -n ai-agent -l app=ai-agent
   kubectl logs -n ai-agent -l app=ai-agent --previous --tail=50
   ```
2. **If `ImagePullBackOff`:** Verify the ECR image tag exists and the EKS node IAM role has `AmazonEC2ContainerRegistryReadOnly`.
3. **If Pod Security Admission blocks creation:** Confirm `securityContext` sets `runAsNonRoot: true`, `allowPrivilegeEscalation: false`, `readOnlyRootFilesystem: true`, and drops `ALL` capabilities.

---

## 3. Emergency Rollback to Prior Immutable Image
**Option A — Via Jenkins (Recommended):**
1. Open the `01-production-ai-agent` job → **Build with Parameters**.
2. Set `PIPELINE_ACTION = rollback`.
3. Optionally enter `ROLLBACK_IMAGE_TAG` (e.g., `build-14`), or leave blank to run `kubectl rollout undo`.

**Option B — Direct `kubectl`:**
```bash
kubectl rollout undo deployment/ai-agent -n ai-agent
kubectl rollout status deployment/ai-agent -n ai-agent --timeout=180s
```

---

## 4. `kubectl` Access Recovery (`You must be logged in to the server`)
**Cause:** The EKS cluster was provisioned by `Jenkins-DevOps-Role` and your IAM principal is missing from EKS Access Entries.

**Resolution:**
* **Permanent (IaC):** Add your IAM role ARN to `operator_principal_arns` in `terraform/variables.tf` and apply via Jenkins.
* **Break-glass (AWS CLI):**
  ```bash
  CALLER_ARN=$(aws sts get-caller-identity --query Arn --output text)
  aws eks create-access-entry --region us-east-1 --cluster-name ai-agent-eks --principal-arn "$CALLER_ARN"
  aws eks associate-access-policy --region us-east-1 --cluster-name ai-agent-eks \
    --principal-arn "$CALLER_ARN" \
    --policy-arn arn:aws:eks::aws:cluster-access-policy/AmazonEKSClusterAdminPolicy \
    --access-scope type=cluster
  ```