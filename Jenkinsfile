pipeline {
    agent any

    parameters {
        choice(
            name: 'TF_ACTION',
            choices: ['plan', 'apply', 'destroy'],
            description: 'plan = dry-run (default on push), apply = provision AWS infra, destroy = tear down to save cost'
        )
    }

    stages {
        stage('Terraform Init & Validate') {
            steps {
                dir('terraform') {
                    sh '''
                        terraform init -input=false
                        terraform fmt -check || true
                        terraform validate
                    '''
                }
            }
        }

        stage('Terraform Plan') {
            when { expression { params.TF_ACTION == 'plan' } }
            steps {
                dir('terraform') {
                    sh 'terraform plan -input=false'
                }
            }
        }

        stage('Terraform Apply') {
            when { expression { params.TF_ACTION == 'apply' } }
            steps {
                dir('terraform') {
                    sh 'terraform apply -auto-approve -input=false'
                }
            }
        }

        stage('Terraform Destroy') {
            when { expression { params.TF_ACTION == 'destroy' } }
            steps {
                dir('terraform') {
                    sh 'terraform destroy -auto-approve -input=false'
                }
            }
        }
    }
}