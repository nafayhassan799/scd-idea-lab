pipeline {
    agent { label 'idea-lab-delivery' }
    options {
        timestamps()
        disableConcurrentBuilds()
        skipDefaultCheckout()
        timeout(time: 75, unit: 'MINUTES')
    }
    parameters {
        booleanParam(name: 'DEPLOY_MODEL', defaultValue: false, description: 'Update a test-cluster model workload with verified weights already mounted')
    }
    triggers { pollSCM('H/15 * * * *') }
    environment {
        DELIVERY_OUTPUT = "delivery-results/${BUILD_TAG}"
    }
    stages {
        stage('Checkout and test') {
            steps {
                checkout scm
                sh '''
                    set -eu
                    mkdir -p "$DELIVERY_OUTPUT"
                    git rev-parse HEAD > "$DELIVERY_OUTPUT/revision.txt"
                    python -m pip check
                    python -m ruff check .
                    python -m mypy contracts services jobs
                    python -m unittest discover -s tests
                '''
            }
        }
        stage('Build commit images') {
            steps {
                sh '''
                    set -eu
                    : "${SCD_REGISTRY:?Configure the test image registry on this agent}"
                    revision=$(cat "$DELIVERY_OUTPUT/revision.txt")
                    images="$DELIVERY_OUTPUT/images.tsv"
                    : > "$images"
                    build() {
                        name=$1
                        file=$2
                        shift 2
                        image="$SCD_REGISTRY/idea-lab/$name:$revision"
                        docker build -f "$file" --label "org.opencontainers.image.revision=$revision" -t "$image" "$@" .
                        printf '%s\t%s\n' "$name" "$image" >> "$images"
                    }
                    for name in ui gateway profiles orchestrator verdict critic ideation agentops scouts tools trends; do
                        build "$name" "services/$name/Dockerfile"
                    done
                    build kb services/kb/Dockerfile --target kb
                    build ingestion services/kb/Dockerfile --target ingestion
                    build validation services/validation_scorers/Dockerfile
                    build model services/scoring_model/Dockerfile
                    build evaluation jobs/evaluation/Dockerfile
                '''
            }
        }
        stage('Scan images') {
            steps {
                sh '''
                    set -eu
                    mkdir -p "$DELIVERY_OUTPUT/scans"
                    status=0
                    while read -r name image; do
                        trivy image --image-src docker --scanners vuln --severity HIGH,CRITICAL \
                            --format json --output "$DELIVERY_OUTPUT/scans/$name.json" --exit-code 1 "$image" || status=1
                    done < "$DELIVERY_OUTPUT/images.tsv"
                    exit "$status"
                '''
            }
        }
        stage('Push scanned images') {
            steps {
                withCredentials([usernamePassword(credentialsId: 'idea-lab-test-registry', usernameVariable: 'REGISTRY_USER', passwordVariable: 'REGISTRY_PASSWORD')]) {
                    sh '''
                        set +x
                        set -eu
                        export DOCKER_CONFIG
                        DOCKER_CONFIG=$(mktemp -d)
                        trap 'rm -f "$DOCKER_CONFIG/config.json"; rmdir "$DOCKER_CONFIG"' EXIT
                        printf '%s' "$REGISTRY_PASSWORD" | docker login "$SCD_REGISTRY" --username "$REGISTRY_USER" --password-stdin
                        while read -r name image; do
                            docker push "$image"
                        done < "$DELIVERY_OUTPUT/images.tsv"
                    '''
                }
            }
        }
        stage('Deploy and smoke test') {
            steps {
                withCredentials([file(credentialsId: 'idea-lab-test-kubeconfig', variable: 'KUBECONFIG')]) {
                    sh '''
                        set -eu
                        : "${SCD_TEST_KUBE_CONTEXT:?Configure the test context name}"
                        : "${SCD_TEST_BASE_URL:?Configure the test ingress base URL}"
                        kube() { kubectl --context "$SCD_TEST_KUBE_CONTEXT" -n idea-validator "$@"; }
                        previous="$DELIVERY_OUTPUT/previous-images.tsv"
                        : > "$previous"
                        restore() {
                            status=$?
                            if [ "$status" -eq 0 ]; then return; fi
                            while read -r workload container old_image; do
                                kube set image "$workload" "$container=$old_image" || true
                            done < "$previous"
                            while read -r workload container old_image; do
                                kube rollout status "$workload" --timeout=180s || true
                            done < "$previous"
                        }
                        trap restore EXIT
                        while read -r name image; do
                            container=app
                            case "$name" in
                                ingestion|evaluation) continue ;;
                                model) [ "$DEPLOY_MODEL" = true ] || continue; workload=deployment/model ;;
                                tools) workload=statefulset/tools ;;
                                *) workload="deployment/$name" ;;
                            esac
                            old_image=$(kube get "$workload" -o "jsonpath={.spec.template.spec.containers[?(@.name=='$container')].image}")
                            test -n "$old_image"
                            printf '%s\t%s\t%s\n' "$workload" "$container" "$old_image" >> "$previous"
                            kube set image "$workload" "$container=$image"
                        done < "$DELIVERY_OUTPUT/images.tsv"
                        while read -r workload container old_image; do
                            kube rollout status "$workload" --timeout=180s
                        done < "$previous"
                        curl --fail --silent --show-error --max-time 15 "$SCD_TEST_BASE_URL/api/ready" > "$DELIVERY_OUTPUT/smoke.json"
                        python -c 'import json, sys; assert json.load(open(sys.argv[1]))["status"] == "ready"' "$DELIVERY_OUTPUT/smoke.json"
                    '''
                }
            }
        }
    }
    post {
        always {
            archiveArtifacts artifacts: "${env.DELIVERY_OUTPUT}/**", allowEmptyArchive: true
        }
    }
}
