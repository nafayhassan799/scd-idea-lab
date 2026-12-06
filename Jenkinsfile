// Delivery is restricted to the trusted agent and the isolated Phase 7 cluster.
def images = [
    [name: 'profiles', file: 'services/profiles/Dockerfile', target: ''],
    [name: 'verdict', file: 'services/verdict/Dockerfile', target: ''],
    [name: 'critic', file: 'services/critic/Dockerfile', target: ''],
    [name: 'ideation', file: 'services/ideation/Dockerfile', target: ''],
    [name: 'agentops', file: 'services/agentops/Dockerfile', target: ''],
    [name: 'orchestrator', file: 'services/orchestrator/Dockerfile', target: ''],
    [name: 'gateway', file: 'services/gateway/Dockerfile', target: ''],
    [name: 'ui', file: 'services/ui/Dockerfile', target: ''],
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
    parameters {
        booleanParam(name: 'INJECT_FAILURE', defaultValue: false, description: 'Alter a disposable verdict fixture to demonstrate the quality gate.')
        booleanParam(name: 'DEPLOY_MODEL', defaultValue: false, description: 'Roll out M10 when the verified model artifact is already mounted.')
    }
    options { timestamps(); timeout(time: 120, unit: 'MINUTES'); disableConcurrentBuilds(); skipDefaultCheckout() }
    environment { KB_MODEL_DIR = '/opt/idea-lab-model'; TOKENIZERS_PARALLELISM = 'false' }
    stages {
        stage('Initialize build results') {
            steps {
                script {
                    env.RESULTS_READY = 'false'
                    def rolloutOrder = ['tools', 'scouts', 'kb', 'trends', 'validation', 'model',
                                        'profiles', 'verdict', 'critic', 'ideation', 'agentops', 'orchestrator', 'gateway', 'ui']
                    env.DELIVERY_WORKLOADS = rolloutOrder.findAll { it != 'model' || params.DEPLOY_MODEL }
                        .collect { it == 'tools' ? 'statefulset/tools' : "deployment/${it}" }.join(' ')
                    env.RESULTS_DIR = "p7-results/${env.JOB_NAME.replaceAll('[^A-Za-z0-9_.-]', '_')}/${env.BUILD_NUMBER}"
                    dir(env.RESULTS_DIR) { deleteDir() }
                    sh 'mkdir -p "$RESULTS_DIR"'
                    env.RESULTS_READY = 'true'
                }
            }
        }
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
                    mkdir -p "$RESULTS_DIR"
                    git rev-parse HEAD > ${RESULTS_DIR}/revision.txt
                    test "$(cat ${RESULTS_DIR}/revision.txt)" = "$GIT_COMMIT"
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
                    : "${SCD_TEST_BASE_URL:?Configure the isolated test ingress URL on the Jenkins agent}"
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
                sh '''set +x
                    set -eu
                    .venv-ci/bin/python -m unittest discover -s tests -v
                    mkdir -p ${RESULTS_DIR}/fixture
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
                    .venv-ci/bin/python -m jobs.ingestion.evaluate --gate > ${RESULTS_DIR}/retrieval.json
                    if [ "$INJECT_FAILURE" = true ]; then
                        .venv-ci/bin/python -c 'import json,os; p=json.load(open("data/evaluation/verdict-v1.json")); c=next(x for x in p["cases"] if x["partition"]=="final" and x["fixture_verdict"]=="GO"); c["fixture_verdict"]="NO-GO"; json.dump(p,open(os.environ["RESULTS_DIR"]+"/false-go.json","w"))'
                        .venv-ci/bin/python -m jobs.evaluation fixture --verdict-fixture ${RESULTS_DIR}/false-go.json --retrieval-report ${RESULTS_DIR}/retrieval.json --output ${RESULTS_DIR}/fixture --run-id "jenkins-delivery-${BUILD_NUMBER}"
                    else
                        .venv-ci/bin/python -m jobs.evaluation fixture --retrieval-report ${RESULTS_DIR}/retrieval.json --output ${RESULTS_DIR}/fixture --run-id "jenkins-delivery-${BUILD_NUMBER}"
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
                                set -- -f "$IMAGE_FILE" --label "org.opencontainers.image.revision=$GIT_COMMIT" -t "$tag"
                                if [ -n "${IMAGE_TARGET:-}" ]; then set -- "$@" --target "$IMAGE_TARGET"; fi
                                docker build "$@" .
                                expected_user=10001
                                [ "$IMAGE_NAME" != ui ] || expected_user=101
                                test "$(docker image inspect --format '{{.Config.User}}' "$tag")" = "$expected_user"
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
                                  -v idea-lab-p7-trivy-cache-v2:/root/.cache/ \
                                  aquasec/trivy@sha256:be1190afcb28352bfddc4ddeb71470835d16462af68d310f9f4bca710961a41e \
                                  image --no-progress --scanners vuln --severity HIGH,CRITICAL --exit-code 1 --format json \
                                  "localhost:15000/idea-lab/$IMAGE_NAME:$GIT_COMMIT" > "${RESULTS_DIR}/trivy-$IMAGE_NAME.json"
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
                                docker push "$tag" > "${RESULTS_DIR}/push-$IMAGE_NAME.log"
                                docker image inspect --format '{{index .RepoDigests 0}}' "$tag" > "${RESULTS_DIR}/digest-$IMAGE_NAME.txt"
                                grep -q '^localhost:15000/idea-lab/' "${RESULTS_DIR}/digest-$IMAGE_NAME.txt"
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
                    for workload in $DELIVERY_WORKLOADS; do kubectl --context idea-lab-p7 -n idea-validator get "$workload" >/dev/null; done
                    : > ${RESULTS_DIR}/changed-deployments.txt
                    for workload in $DELIVERY_WORKLOADS; do
                        name=${workload#*/}
                        ref=$(sed 's|^localhost:15000/|registry:5000/|' "${RESULTS_DIR}/digest-$name.txt")
                        kubectl --context idea-lab-p7 -n idea-validator get "$workload" -o json > "${RESULTS_DIR}/before-$name.json"
                        current=$(.venv-ci/bin/python -c 'import json,sys; x=json.load(open(sys.argv[1])); print(next(c["image"] for c in x["spec"]["template"]["spec"]["containers"] if c["name"]=="app"))' "${RESULTS_DIR}/before-$name.json")
                        if [ "$current" = "$ref" ]; then continue; fi
                        kubectl --context idea-lab-p7 -n idea-validator set image "$workload" "app=$ref"
                        printf '%s\\n' "$workload" >> ${RESULTS_DIR}/changed-deployments.txt
                    done
                '''
            }
        }
        stage('Rollout and smoke') {
            steps {
                sh '''set -eu
                    for workload in $DELIVERY_WORKLOADS; do
                        name=${workload#*/}
                        if [ "$name" = trends ]; then
                            # M7 readiness depends on a revision-matched refresh, but its
                            # refresh Service can reach a running pod before it is ready.
                            export TRENDS_REF=$(sed 's|^localhost:15000/|registry:5000/|' "${RESULTS_DIR}/digest-trends.txt")
                            running=0
                            for attempt in $(seq 1 90); do
                                if kubectl --context idea-lab-p7 -n idea-validator get pods -l app=trends -o json | \
                                  .venv-ci/bin/python -c 'import json,os,sys; p=json.load(sys.stdin); sys.exit(0 if any(not x["metadata"].get("deletionTimestamp") and any(c.get("name")=="app" and c.get("image")==os.environ["TRENDS_REF"] for c in x["spec"]["containers"]) and any(c.get("name")=="app" and "running" in c.get("state",{}) for c in x.get("status",{}).get("containerStatuses",[])) for x in p["items"]) else 1)'; then running=1; break; fi
                                sleep 2
                            done
                            test "$running" = 1
                            kubectl --context idea-lab-p7 -n idea-validator get cronjob trends-refresh -o json > "${RESULTS_DIR}/before-trends-cronjob.json"
                            kubectl --context idea-lab-p7 -n idea-validator set image cronjob/trends-refresh "refresh=$TRENDS_REF"
                            printf '%s\\n' changed > "${RESULTS_DIR}/changed-trends-cronjob.txt"
                            refresh_job="trends-delivery-${BUILD_NUMBER}"
                            kubectl --context idea-lab-p7 -n idea-validator create job "$refresh_job" --from=cronjob/trends-refresh
                            kubectl --context idea-lab-p7 -n idea-validator wait --for=condition=complete "job/$refresh_job" --timeout=180s || {
                                kubectl --context idea-lab-p7 -n idea-validator logs "job/$refresh_job" > "${RESULTS_DIR}/trends-refresh.log" 2>&1 || true
                                exit 1
                            }
                            kubectl --context idea-lab-p7 -n idea-validator logs "job/$refresh_job" > "${RESULTS_DIR}/trends-refresh.log"
                        fi
                        kubectl --context idea-lab-p7 -n idea-validator rollout status "$workload" --timeout=180s
                        kubectl --context idea-lab-p7 -n idea-validator get pods -l "app=$name" -o json > "${RESULTS_DIR}/pods-$name.json"
                        ref=$(sed 's|^localhost:15000/|registry:5000/|' "${RESULTS_DIR}/digest-$name.txt")
                        .venv-ci/bin/python -m jobs.delivery.verify_images "${RESULTS_DIR}/pods-$name.json" "$ref" linux amd64
                    done
                    .venv-ci/bin/python -c 'import json,os,sys,urllib.request; base=os.environ["SCD_TEST_BASE_URL"].rstrip("/"); response=urllib.request.urlopen(base+"/api/ready",timeout=15); data=json.load(response); json.dump(data,sys.stdout); sys.exit(data.get("status")!="ready")' > "${RESULTS_DIR}/ingress-readiness.json"
                    export EVAL_JOB="evaluation-delivery-${BUILD_NUMBER}"
                    export EVAL_IMAGE=$(sed 's|^localhost:15000/|registry:5000/|' ${RESULTS_DIR}/digest-evaluation.txt)
                    .venv-ci/bin/python -c 'import os,yaml; p=yaml.safe_load(open("k8s/evaluation/fixture.yaml")); p["metadata"]["name"]=os.environ["EVAL_JOB"]; p["spec"]["template"]["spec"]["containers"][0]["image"]=os.environ["EVAL_IMAGE"]; yaml.safe_dump(p,open(os.environ["RESULTS_DIR"]+"/evaluation-job.yaml","w"))'
                    kubectl --context idea-lab-p7 -n idea-validator apply -f ${RESULTS_DIR}/evaluation-job.yaml
                    kubectl --context idea-lab-p7 -n idea-validator wait --for=condition=complete "job/$EVAL_JOB" --timeout=180s
                    kubectl --context idea-lab-p7 -n idea-validator logs "job/$EVAL_JOB" > ${RESULTS_DIR}/evaluation-job.log
                    kubectl --context idea-lab-p7 -n idea-validator create configmap phase7-delivery-images \
                      --from-literal="evaluation=$EVAL_IMAGE" --from-literal="revision=$GIT_COMMIT" \
                      --dry-run=client -o yaml | kubectl --context idea-lab-p7 -n idea-validator apply -f -
                '''
            }
        }
    }
    post {
        failure {
            script { if (env.RESULTS_READY == 'true') { sh '''
                if [ -s ${RESULTS_DIR}/changed-deployments.txt ]; then
                    tac ${RESULTS_DIR}/changed-deployments.txt | while read -r workload; do
                        kubectl --context idea-lab-p7 -n idea-validator rollout undo "$workload" || echo "Rollback failed: $workload"
                    done > ${RESULTS_DIR}/rollback.log 2>&1
                fi
                if [ -s ${RESULTS_DIR}/changed-trends-cronjob.txt ]; then
                    previous=$(.venv-ci/bin/python -c 'import json,sys; x=json.load(open(sys.argv[1])); print(next(c["image"] for c in x["spec"]["jobTemplate"]["spec"]["template"]["spec"]["containers"] if c["name"]=="refresh"))' "${RESULTS_DIR}/before-trends-cronjob.json")
                    kubectl --context idea-lab-p7 -n idea-validator set image cronjob/trends-refresh "refresh=$previous" >> ${RESULTS_DIR}/rollback.log 2>&1 || echo 'CronJob rollback failed' >> ${RESULTS_DIR}/rollback.log
                fi
                if [ -s ${RESULTS_DIR}/changed-deployments.txt ]; then
                    tac ${RESULTS_DIR}/changed-deployments.txt | while read -r workload; do
                        [ "$workload" = deployment/trends ] && continue
                        kubectl --context idea-lab-p7 -n idea-validator rollout status "$workload" --timeout=180s || echo "Rollback not ready: $workload"
                    done >> ${RESULTS_DIR}/rollback.log 2>&1
                    if grep -qx 'deployment/trends' ${RESULTS_DIR}/changed-deployments.txt; then
                        refreshed=0
                        for attempt in $(seq 1 30); do
                            if kubectl --context idea-lab-p7 -n idea-validator exec deployment/trends -- python -m services.trends.refresh --job-id "rollback-${BUILD_NUMBER}" >> ${RESULTS_DIR}/rollback.log 2>&1; then refreshed=1; break; fi
                            sleep 2
                        done
                        [ "$refreshed" = 1 ] || echo 'Rollback trends refresh failed' >> ${RESULTS_DIR}/rollback.log
                        kubectl --context idea-lab-p7 -n idea-validator rollout status deployment/trends --timeout=180s >> ${RESULTS_DIR}/rollback.log 2>&1 || echo 'Rollback trends not ready' >> ${RESULTS_DIR}/rollback.log
                    fi
                fi
            ''' } }
        }
        always {
            sh 'docker rm -f "idea-lab-p7-delivery-db-${BUILD_NUMBER}" >/dev/null 2>&1 || true'
        }
        cleanup {
            script { if (env.RESULTS_READY == 'true') { archiveArtifacts artifacts: "${env.RESULTS_DIR}/**", allowEmptyArchive: true } }
        }
    }
}
