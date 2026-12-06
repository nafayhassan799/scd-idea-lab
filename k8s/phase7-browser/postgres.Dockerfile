FROM postgres:17-alpine@sha256:f9cf3e1f0066f0eb0c48707d864f0ac5941e9ff454a072077d97a4d278d07d73
# The cluster starts PostgreSQL directly as UID 70; root-only gosu is unused.
RUN rm /usr/local/bin/gosu
USER 70:70
