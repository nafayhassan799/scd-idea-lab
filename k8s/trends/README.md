# M7 deployment overlay

This directory is an additive M7 overlay prepared against the restricted `idea-validator` namespace and app-label conventions in Nafay's Kubernetes baseline and scouting branches. Run `kubectl kustomize k8s/trends` to render it for review.

Before a cluster deployment, prepare the M6 service and its persistent pgvector store. Add `app: kb` ingress for `app: trends` on TCP 8000. The shared baseline supplies default-deny and DNS egress. Enable orchestrator and ideation egress to `app: trends` only when integrating live calls. Use the three named Secrets and replace the development image with the registry's verified SHA tag. Keep M7 at one replica while it uses a single-writer PVC. The internal Service publishes addresses before readiness so the authenticated refresh can bootstrap the first snapshot.

The CronJob calls the refresh endpoint using the refresh credential. Trigger an initial run after deploy with `kubectl create job --from=cronjob/trends-refresh trends-initial -n idea-validator`. Validate probes, resources, rollout and network isolation on the designated project cluster before relying on the manifests.
