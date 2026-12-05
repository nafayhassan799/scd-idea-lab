// Delivery is restricted to the trusted agent and the isolated Phase 7 cluster.
def images = [
    [name: 'tools', file: 'services/tools/Dockerfile', target: ''],
    [name: 'scouts', file: 'services/scouts/Dockerfile', target: ''],
    [name: 'kb', file: 'services/kb/Dockerfile', target: 'kb'],
    [name: 'ingestion', file: 'services/kb/Dockerfile', target: 'ingestion'],
    [name: 'trends', file: 'services/trends/Dockerfile', target: ''],
    [name: 'validation', file: 'services/validation_scorers/Dockerfile', target: ''],
    [name: 'model', file: 'services/scoring_model/Dockerfile', target: ''],
    [name: 'evaluation', file: 'jobs/evaluation/Dockerfile', target: '']
]
pipeline {
    agent { label 'idea-lab-evaluation' }
    parameters { booleanParam(name: 'INJECT_FAILURE', defaultValue: false, description: 'Alter a disposable verdict fixture to demonstrate the quality gate.') }
    options { timestamps(); timeout(time: 120, unit: 'MINUTES'); disableConcurrentBuilds(); skipDefaultCheckout() }
    environment { KB_MODEL_DIR = '/opt/idea-lab-model'; TOKENIZERS_PARALLELISM = 'false' }
    stages {
        stage('Checkout and verify commit') {
            steps {
                script {
                    def revision = checkout scm
                    env.GIT_COMMIT = revision.GIT_COMMIT
                    if (!env.GIT_COMMIT) { error('SCM checkout did not return a commit SHA') }
                }
                sh '''set -eu
                    git diff --exit-code
                    git diff --cached --exit-code
                    rm -rf delivery-results
                    mkdir -p delivery-results
                    git rev-parse HEAD > delivery-results/revision.txt
                    test "$(cat delivery-results/revision.txt)" = "$GIT_COMMIT"
                '''
            }
        }
        stage('Environment preflight') {
            steps {
                sh '''set -eu
                    python3 --version
                    git --version
                    docker version
                    kubectl --context idea-lab-p7 get namespace idea-validator
                    test -r "$KB_MODEL_DIR/tokenizer.json"
                    df -h .
                    python3 -m venv .venv-ci
                    .venv-ci/bin/pip install -r requirements-dev.txt
                    .venv-ci/bin/pip check
                '''
            }
        }
        stage('Lint and type checks') {
            steps { sh '.venv-ci/bin/python -m ruff check . && .venv-ci/bin/python -m mypy contracts services jobs' }
        }
        stage('Tests and quality gates') {
            steps {
                sh '''set -eu
                    .venv-ci/bin/python -m unittest discover -s tests -v
                    mkdir -p delivery-results/fixture
                    docker run -d --name "idea-lab-p7-delivery-db-${BUILD_NUMBER}" --network idea-lab-p7 --memory 512m \
                      -e POSTGRES_USER=kb -e POSTGRES_DB=kb_eval -e POSTGRES_PASSWORD=fixture-only \
                      pgvector/pgvector:0.8.2-pg17 >/dev/null
                    ready=0
                    for attempt in $(seq 1 60); do
                        if docker exec "idea-lab-p7-delivery-db-${BUILD_NUMBER}" pg_isready -U kb -d kb_eval >/dev/null; then ready=1; break; fi
                        sleep 2
                    done
                    test "$ready" = 1
                    export KB_EVAL_DATABASE_URL="postgresql://kb:fixture-only@idea-lab-p7-delivery-db-${BUILD_NUMBER}:5432/kb_eval"
                    .venv-ci/bin/python -m jobs.ingestion.evaluate --gate > delivery-results/retrieval.json
                    if [ "$INJECT_FAILURE" = true ]; then
                        .venv-ci/bin/python -c 'import json; p=json.load(open("data/evaluation/verdict-v1.json")); c=next(x for x in p["cases"] if x["partition"]=="final" and x["fixture_verdict"]=="GO"); c["fixture_verdict"]="NO_GO"; json.dump(p,open("delivery-results/false-go.json","w"))'
                        .venv-ci/bin/python -m jobs.evaluation fixture --verdict-fixture delivery-results/false-go.json --retrieval-report delivery-results/retrieval.json --output delivery-results/fixture --run-id "jenkins-delivery-${BUILD_NUMBER}"
                    else
                        .venv-ci/bin/python -m jobs.evaluation fixture --retrieval-report delivery-results/retrieval.json --output delivery-results/fixture --run-id "jenkins-delivery-${BUILD_NUMBER}"
                    fi
                '''
            }
        }
        stage('Build commit images') {
            steps {
                script {
                    for (def image : images) {
                        withEnv(["IMAGE_NAME=${image.name}", "IMAGE_FILE=${image.file}", "IMAGE_TARGET=${image.target}"]) {
                            sh '''set -eu
                                tag="localhost:15000/idea-lab/$IMAGE_NAME:$GIT_COMMIT"
                                if [ -n "${IMAGE_TARGET:-}" ]; then docker build -f "$IMAGE_FILE" --target "$IMAGE_TARGET" -t "$tag" .; else docker build -f "$IMAGE_FILE" -t "$tag" .; fi
                                test "$(docker image inspect --format '{{.Config.User}}' "$tag")" = 10001
                            '''
                        }
                    }
                }
            }
        }
        stage('Vulnerability scan') {
            steps {
                script {
                    for (def image : images) {
                        withEnv(["IMAGE_NAME=${image.name}"]) {
                            sh '''set -eu
                                docker run --rm --memory 768m -v /var/run/docker.sock:/var/run/docker.sock \
                                  -v idea-lab-p7-trivy-cache:/root/.cache/ \
                                  aquasec/trivy@sha256:be1190afcb28352bfddc4ddeb71470835d16462af68d310f9f4bca710961a41e \
                                  image --no-progress --scanners vuln --severity CRITICAL --exit-code 1 --format json \
                                  "localhost:15000/idea-lab/$IMAGE_NAME:$GIT_COMMIT" > "delivery-results/trivy-$IMAGE_NAME.json"
                            '''
                        }
                    }
                }
            }
        }
        stage('Push commit images') {
            steps {
                script {
                    for (def image : images) {
                        withEnv(["IMAGE_NAME=${image.name}"]) {
                            sh '''set -eu
                                tag="localhost:15000/idea-lab/$IMAGE_NAME:$GIT_COMMIT"
                                docker push "$tag" > "delivery-results/push-$IMAGE_NAME.log"
                                docker image inspect --format '{{index .RepoDigests 0}}' "$tag" > "delivery-results/digest-$IMAGE_NAME.txt"
                                grep -q '^localhost:15000/idea-lab/' "delivery-results/digest-$IMAGE_NAME.txt"
                            '''
                        }
                    }
                }
            }
        }
        stage('Kubernetes deployment') {
            steps {
                // Fail before changing anything unless all integration workloads exist.
                sh '''set -eu
                    for name in tools scouts kb trends validation model; do kubectl --context idea-lab-p7 -n idea-validator get deployment "$name" >/dev/null; done
                    : > delivery-results/changed-deployments.txt
                    for name in tools scouts kb trends validation model; do
                        ref=$(sed 's|^localhost:15000/|registry:5000/|' "delivery-results/digest-$name.txt")
                        kubectl --context idea-lab-p7 -n idea-validator get deployment "$name" -o json > "delivery-results/before-$name.json"
                        current=$(.venv-ci/bin/python -c 'import json,sys; x=json.load(open(sys.argv[1])); print(next(c["image"] for c in x["spec"]["template"]["spec"]["containers"] if c["name"]=="app"))' "delivery-results/before-$name.json")
                        if [ "$current" = "$ref" ]; then continue; fi
                        kubectl --context idea-lab-p7 -n idea-validator set image "deployment/$name" "app=$ref"
                        printf '%s\\n' "$name" >> delivery-results/changed-deployments.txt
                    done
                '''
            }
        }
        stage('Rollout and smoke') {
            steps {
                sh '''set -eu
                    for name in tools scouts kb trends validation model; do
                        kubectl --context idea-lab-p7 -n idea-validator rollout status "deployment/$name" --timeout=180s
                        kubectl --context idea-lab-p7 -n idea-validator get pods -l "app=$name" -o json > "delivery-results/pods-$name.json"
                        digest=$(sed 's/.*@//' "delivery-results/digest-$name.txt")
                        .venv-ci/bin/python -c 'import json,sys; p=json.load(open(sys.argv[1])); d=sys.argv[2]; assert p["items"] and all(any(s.get("ready") and s.get("imageID", "").endswith(d) for s in x.get("status",{}).get("containerStatuses",[])) for x in p["items"] if not x["metadata"].get("deletionTimestamp"))' "delivery-results/pods-$name.json" "$digest"
                    done
                    export EVAL_JOB="evaluation-delivery-${BUILD_NUMBER}"
                    export EVAL_IMAGE=$(sed 's|^localhost:15000/|registry:5000/|' delivery-results/digest-evaluation.txt)
                    .venv-ci/bin/python -c 'import os,yaml; p=yaml.safe_load(open("k8s/evaluation/fixture.yaml")); p["metadata"]["name"]=os.environ["EVAL_JOB"]; p["spec"]["template"]["spec"]["containers"][0]["image"]=os.environ["EVAL_IMAGE"]; yaml.safe_dump(p,open("delivery-results/evaluation-job.yaml","w"))'
                    kubectl --context idea-lab-p7 -n idea-validator apply -f delivery-results/evaluation-job.yaml
                    kubectl --context idea-lab-p7 -n idea-validator wait --for=condition=complete "job/$EVAL_JOB" --timeout=180s
                    kubectl --context idea-lab-p7 -n idea-validator logs "job/$EVAL_JOB" > delivery-results/evaluation-job.log
                '''
            }
        }
    }
    post {
        failure {
            sh '''
                if [ -s delivery-results/changed-deployments.txt ]; then
                    tac delivery-results/changed-deployments.txt | while read -r name; do
                        kubectl --context idea-lab-p7 -n idea-validator rollout undo "deployment/$name" || echo "Rollback failed: $name"
                        kubectl --context idea-lab-p7 -n idea-validator rollout status "deployment/$name" --timeout=180s || echo "Rollback not ready: $name"
                    done > delivery-results/rollback.log 2>&1
                fi
            '''
        }
        always {
            sh 'docker rm -f "idea-lab-p7-delivery-db-${BUILD_NUMBER}" >/dev/null 2>&1 || true'
            archiveArtifacts artifacts: 'delivery-results/**', allowEmptyArchive: true
        }
    }
}
