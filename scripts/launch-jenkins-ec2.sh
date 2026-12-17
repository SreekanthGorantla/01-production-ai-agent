#!/bin/bash
set -e
export MSYS_NO_PATHCONV=1

REGION="${AWS_REGION:-us-east-1}"
ROLE_NAME="Jenkins-DevOps-Role"
PROFILE_NAME="Jenkins-DevOps-Profile"
SG_NAME="jenkins-devops-sg"
KEY_NAME="jenkins-devops-key"
INSTANCE_NAME="jenkins-devops-2027"

echo "=== 1. Creating IAM Role & Instance Profile ==="
if ! aws iam get-role --role-name "$ROLE_NAME" >/dev/null 2>&1; then
  aws iam create-role --role-name "$ROLE_NAME" \
    --assume-role-policy-document '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"ec2.amazonaws.com"},"Action":"sts:AssumeRole"}]}' >/dev/null
  aws iam attach-role-policy --role-name "$ROLE_NAME" \
    --policy-arn arn:aws:iam::aws:policy/AdministratorAccess
fi

if ! aws iam get-instance-profile --instance-profile-name "$PROFILE_NAME" >/dev/null 2>&1; then
  aws iam create-instance-profile --instance-profile-name "$PROFILE_NAME" >/dev/null
  aws iam add-role-to-instance-profile --instance-profile-name "$PROFILE_NAME" --role-name "$ROLE_NAME"
  echo "Waiting 10s for IAM Instance Profile propagation..."
  sleep 10
fi

echo "=== 2. Creating Security Group (Ports 22 & 8080) ==="
SG_ID=$(aws ec2 describe-security-groups --region "$REGION" --filters "Name=group-name,Values=$SG_NAME" --query "SecurityGroups[0].GroupId" --output text)
if [ "$SG_ID" = "None" ] || [ -z "$SG_ID" ]; then
  SG_ID=$(aws ec2 create-security-group --region "$REGION" --group-name "$SG_NAME" \
    --description "Security group for Jenkins DevOps EC2" --query "GroupId" --output text)
  aws ec2 authorize-security-group-ingress --region "$REGION" --group-id "$SG_ID" --protocol tcp --port 22 --cidr 0.0.0.0/0
  aws ec2 authorize-security-group-ingress --region "$REGION" --group-id "$SG_ID" --protocol tcp --port 8080 --cidr 0.0.0.0/0
fi

echo "=== 3. Creating SSH Key Pair ==="
if [ ! -f "${KEY_NAME}.pem" ]; then
  aws ec2 create-key-pair --region "$REGION" --key-name "$KEY_NAME" \
    --query "KeyMaterial" --output text > "${KEY_NAME}.pem"
  chmod 400 "${KEY_NAME}.pem"
  echo "Saved private key to ${KEY_NAME}.pem (gitignored)"
fi

echo "=== 4. Fetching Latest Ubuntu 24.04 AMI ==="
AMI_ID=$(aws ssm get-parameter --region "$REGION" \
  --name "/aws/service/canonical/ubuntu/server/24.04/stable/current/amd64/hvm/ebs-gp3/ami-id" \
  --query "Parameter.Value" --output text)

echo "=== 5. Launching t3.medium EC2 Instance ==="
INSTANCE_ID=$(aws ec2 run-instances \
  --region "$REGION" \
  --image-id "$AMI_ID" \
  --count 1 \
  --instance-type t3.medium \
  --key-name "$KEY_NAME" \
  --security-group-ids "$SG_ID" \
  --iam-instance-profile Name="$PROFILE_NAME" \
  --block-device-mappings '[{"DeviceName":"/dev/sda1","Ebs":{"VolumeSize":30,"VolumeType":"gp3"}}]' \
  --user-data file://scripts/jenkins-userdata.sh \
  --tag-specifications "ResourceType=instance,Tags=[{Key=Name,Value=$INSTANCE_NAME}]" \
  --query "Instances[0].InstanceId" --output text)

echo "Waiting for instance $INSTANCE_ID to enter running state..."
aws ec2 wait instance-running --region "$REGION" --instance-ids "$INSTANCE_ID"

PUBLIC_IP=$(aws ec2 describe-instances --region "$REGION" --instance-ids "$INSTANCE_ID" \
  --query "Reservations[0].Instances[0].PublicIpAddress" --output text)

echo "========================================================"
echo "SUCCESS! Jenkins EC2 Instance is running."
echo "Instance ID : $INSTANCE_ID"
echo "Public IP   : $PUBLIC_IP"
echo "Jenkins URL : http://${PUBLIC_IP}:8080 (wait ~3 mins for install)"
echo "SSH Command : ssh -i ${KEY_NAME}.pem ubuntu@${PUBLIC_IP}"
echo "========================================================"