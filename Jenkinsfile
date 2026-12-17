pipeline {
    agent any

    stages {
        stage('Verify DevOps Toolchain') {
            steps {
                sh '''
                    echo "=== Verifying AWS & DevOps Tools ==="
                    git --version
                    aws --version
                    aws sts get-caller-identity
                    terraform -version
                    docker --version
                    kubectl version --client
                '''
            }
        }
    }

    post {
        success {
            echo "Toolchain verification passed. Ready for Project 1 Terraform & EKS!"
        }
        failure {
            echo "Toolchain verification failed. Check the EC2 User Data installation logs."
        }
    }
}
