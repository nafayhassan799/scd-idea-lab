FROM jenkins/inbound-agent:3355.v388858a_47b_33-1-jdk21@sha256:0224e85c15991000a4a53152e3301b2539007976a1c7711fd6459f6fab36d855

USER root
RUN apt-get update \
    && apt-get install -y --no-install-recommends python3 python3-venv python3-pip docker-cli docker-buildx curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*
ARG KUBECTL_VERSION=v1.37.0
RUN curl --retry 5 --retry-all-errors --retry-delay 3 -fsSLo /usr/local/bin/kubectl "https://dl.k8s.io/release/${KUBECTL_VERSION}/bin/linux/amd64/kubectl" \
    && curl --retry 5 --retry-all-errors --retry-delay 3 -fsSLo /tmp/kubectl.sha256 "https://dl.k8s.io/release/${KUBECTL_VERSION}/bin/linux/amd64/kubectl.sha256" \
    && echo "$(cat /tmp/kubectl.sha256)  /usr/local/bin/kubectl" | sha256sum -c - \
    && chmod 0755 /usr/local/bin/kubectl \
    && rm /tmp/kubectl.sha256
USER jenkins
