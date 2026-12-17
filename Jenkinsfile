pipeline {
    agent any

    parameters {
        choice(
            name: 'PIPELINE_ACTION',
            choices: ['ci-plan', 'apply-and-deploy', 'deploy-only', 'destroy'],
            description: 'ci-plan = $0 CI/security checks + TF plan; apply-and-deploy = full provision & deploy; deploy-only = app redeploy; destroy = tear down AWS infra'
        )
    }

    environment {
        AWS_REGION  = 'us-east-1'
        IMAGE_LOCAL = "ai-agent:${env.BUILD_NUMBER}"
        ALERT_EMAIL = 'gorantlasreekanth01@gmail.com' // email #2
    }

    stages {
        stage('1. Security & Unit Tests (Pytest + Bandit)') {
            when { expression { params.PIPELINE_ACTION != 'destroy' } }
            steps {
                sh '''
                    docker run --rm -v "$PWD":/work -w /work python:3.12-slim bash -c "
                        pip install --no-cache-dir -q -r app/requirements.txt bandit &&
                        PYTHONPATH=. pytest -v tests/ &&
                        bandit -r app/ -ll
                    "
                '''
            }
        }

        stage('2. Container Build & Trivy Security Scan') {
            when { expression { params.PIPELINE_ACTION != 'destroy' } }
            steps {
                sh '''
                    docker build -f app/Dockerfile -t ${IMAGE_LOCAL} .

                    # Scan Kubernetes manifests for misconfigurations (non-root, RBAC, NetworkPolicy)
                    docker run --rm -v "$PWD":/work aquasec/trivy:latest config \
                        --severity HIGH,CRITICAL --exit-code 1 /work/k8s

                    # Scan built container image for OS/Python CVEs
                    docker run --rm -v /var/run/docker.sock:/var/run/docker.sock aquasec/trivy:latest image \
                        --severity HIGH,CRITICAL --ignore-unfixed --exit-code 1 ${IMAGE_LOCAL}
                '''
            }
        }

        stage('3. Terraform Init, Validate & Plan') {
            when { expression { params.PIPELINE_ACTION != 'deploy-only' } }
            steps {
                dir('terraform') {
                    sh '''
                        terraform init -input=false
                        terraform fmt -check || true
                        terraform validate
                    '''
                }
                script {
                    if (params.PIPELINE_ACTION == 'ci-plan') {
                        dir('terraform') {
                            sh 'terraform plan -input=false'
                        }
                    }
                }
            }
        }

        stage('4. Manual Approval Gate') {
            when { expression { params.PIPELINE_ACTION == 'apply-and-deploy' || params.PIPELINE_ACTION == 'deploy-only' } }
            steps {
                mail(
                    to: "${env.ALERT_EMAIL}",
                    subject: "[ACTION REQUIRED] Approve Deployment: 01-production-ai-agent #${env.BUILD_NUMBER}",
                    body: """All CI, Pytest, Bandit, and Trivy security checks PASSED.

                            Action: ${params.PIPELINE_ACTION}
                            Review and Approve or Abort here:
                            ${env.BUILD_URL}input
                            """
                )
                timeout(time: 30, unit: 'MINUTES') {
                    input(
                        message: "CI & Security Scans passed. Approve deployment (${params.PIPELINE_ACTION})?",
                        ok: 'Approve & Deploy'
                    )
                }
            }
        }

        stage('5. Terraform Apply') {
            when { expression { params.PIPELINE_ACTION == 'apply-and-deploy' } }
            steps {
                dir('terraform') {
                    sh 'terraform apply -auto-approve -input=false'
                }
            }
        }

        stage('6. Push to ECR & Deploy to EKS') {
            when { expression { params.PIPELINE_ACTION == 'apply-and-deploy' || params.PIPELINE_ACTION == 'deploy-only' } }
            steps {
                sh '''
                    ECR_URL=$(terraform -chdir=terraform output -raw ecr_repository_url)
                    CLUSTER_NAME=$(terraform -chdir=terraform output -raw eks_cluster_name)
                    IMAGE_URI="${ECR_URL}:build-${BUILD_NUMBER}"

                    aws ecr get-login-password --region ${AWS_REGION} | docker login --username AWS --password-stdin ${ECR_URL}
                    docker tag ${IMAGE_LOCAL} ${IMAGE_URI}
                    docker push ${IMAGE_URI}

                    aws eks update-kubeconfig --region ${AWS_REGION} --name ${CLUSTER_NAME}

                    kubectl apply -f k8s/00-namespace-rbac.yaml
                    kubectl apply -f k8s/01-network-policy.yaml
                    sed "s|__ECR_IMAGE__|${IMAGE_URI}|g" k8s/02-deployment-service.yaml | kubectl apply -f -

                    kubectl rollout status deployment/ai-agent -n ai-agent --timeout=180s
                '''
            }
        }

        stage('7. Automated Security & Egress Smoke Test') {
            when { expression { params.PIPELINE_ACTION == 'apply-and-deploy' || params.PIPELINE_ACTION == 'deploy-only' } }
            steps {
                sh '''
                    POD=$(kubectl get pods -n ai-agent -l app=ai-agent -o jsonpath='{.items[0].metadata.name}')
                    kubectl exec -n ai-agent ${POD} -- python -c "
import urllib.request, sys

# 1. Verify agent health endpoint responds
assert urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3).status == 200
print('PASS: /health endpoint is healthy')

# 2. Verify EC2 Metadata Service (169.254.169.254) is BLOCKED
try:
    urllib.request.urlopen('http://169.254.169.254/latest/meta-data/', timeout=2)
    sys.exit('FAIL: IMDS was reachable!')
except Exception:
    print('PASS: EC2 IMDS (169.254.169.254) is blocked by NetworkPolicy')

# 3. Verify private VPC subnet (10.0.1.1) is BLOCKED
try:
    urllib.request.urlopen('https://10.0.1.1', timeout=2)
    sys.exit('FAIL: Private subnet was reachable!')
except Exception:
    print('PASS: Private subnet egress (10.0.0.0/8) is blocked by NetworkPolicy')
"
                '''
            }
        }

        stage('8. Terraform Destroy') {
            when { expression { params.PIPELINE_ACTION == 'destroy' } }
            steps {
                dir('terraform') {
                    sh 'terraform destroy -auto-approve -input=false'
                }
            }
        }
    }

    post {
        always {
            sh 'docker rmi -f ${IMAGE_LOCAL} || true'
            script {
                def status = currentBuild.currentResult
                if (status == 'FAILURE' || params.PIPELINE_ACTION != 'ci-plan') {
                    sh """
                        SNS_ARN=\$(terraform -chdir=terraform output -raw sns_topic_arn 2>/dev/null || true)
                        if [ -n "\$SNS_ARN" ]; then
                            aws sns publish --region ${AWS_REGION} \
                                --topic-arn "\$SNS_ARN" \
                                --subject "[Jenkins ${status}] 01-production-ai-agent #${BUILD_NUMBER}" \
                                --message "Action: ${params.PIPELINE_ACTION} | Status: ${status} | Build URL: ${BUILD_URL}" || true
                        fi
                    """
                }
            }
        }
    }
}