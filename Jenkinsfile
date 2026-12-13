// End-to-end CI/CD: Terraform -> Minikube -> Kubeflow -> MLflow -> Model deployment -> NGINX LB
// Runs on a Jenkins agent that has terraform, minikube, kubectl, docker and python3 installed
// and can reach the Minikube cluster (e.g. Jenkins installed on the same machine).
pipeline {
    agent any

    parameters {
        booleanParam(name: 'PROVISION_INFRA', defaultValue: true,  description: 'Run terraform apply')
        booleanParam(name: 'INSTALL_KUBEFLOW', defaultValue: true, description: 'Install Kubeflow Pipelines')
        booleanParam(name: 'RUN_TRAINING',    defaultValue: true,  description: 'Run the Kubeflow training pipeline')
        string(name: 'REPLICAS', defaultValue: '3', description: 'Model server replicas (3-5)')
    }

    environment {
        CLUSTER   = 'mlops'
        IMAGE     = 'iris-model-server:1.0'
        KFP_HOST  = 'http://localhost:8080'
    }

    stages {
        stage('Checkout') {
            steps { checkout scm }
        }

        stage('Terraform: provision cluster') {
            when { expression { params.PROVISION_INFRA } }
            steps {
                dir('infra/terraform') {
                    sh 'terraform init -input=false'
                    sh 'terraform plan -input=false -out=tfplan'
                    sh 'terraform apply -input=false -auto-approve tfplan'
                }
                sh 'kubectl config use-context $CLUSTER && kubectl get nodes -o wide'
            }
        }

        stage('Install Kubeflow Pipelines') {
            when { expression { params.INSTALL_KUBEFLOW } }
            steps {
                sh '''
                  kubectl apply -k k8s/kubeflow/cluster-scoped
                  kubectl wait --for condition=established --timeout=120s crd/applications.app.k8s.io
                  kubectl apply -k k8s/kubeflow/pipelines
                  kubectl wait --for=condition=Ready pods --all -n kubeflow --timeout=1200s
                  kubectl get pods -n kubeflow
                '''
            }
        }

        stage('Deploy MLflow') {
            steps {
                sh '''
                  kubectl apply -k k8s/mlflow
                  kubectl rollout status deployment/mlflow -n mlflow --timeout=300s
                '''
            }
        }

        stage('Compile & run ML pipeline') {
            when { expression { params.RUN_TRAINING } }
            steps {
                sh '''
                  python3 -m venv .venv && . .venv/bin/activate
                  pip install -q -r pipeline/requirements.txt
                  cd pipeline && python iris_pipeline.py
                  kubectl port-forward -n kubeflow svc/ml-pipeline-ui 8080:80 > /tmp/pf-kfp.log 2>&1 &
                  PF=$!; sleep 8
                  python run_pipeline.py --host $KFP_HOST; RC=$?
                  kill $PF || true
                  exit $RC
                '''
                archiveArtifacts artifacts: 'pipeline/iris_pipeline.yaml', fingerprint: true
            }
        }

        stage('Build model server image') {
            steps {
                sh 'minikube -p $CLUSTER image build -t $IMAGE serving/'
            }
        }

        stage('Deploy model (ReplicaSet)') {
            steps {
                sh '''
                  kubectl apply -k k8s/model-serving
                  kubectl scale deployment/iris-model -n ml-serving --replicas=${REPLICAS}
                  kubectl rollout restart deployment/iris-model -n ml-serving
                  kubectl rollout status deployment/iris-model -n ml-serving --timeout=600s
                  ./scripts/verify_distribution.sh
                '''
            }
        }

        stage('Smoke test via NGINX') {
            steps {
                sh '''
                  kubectl port-forward -n ingress-nginx svc/ingress-nginx-controller 8081:80 > /tmp/pf-nginx.log 2>&1 &
                  PF=$!; sleep 5
                  ./scripts/test_load_balancing.sh http://localhost:8081 30; RC=$?
                  kill $PF || true
                  exit $RC
                '''
            }
        }
    }

    post {
        always {
            sh 'kubectl get pods -A -o wide || true'
        }
    }
}
