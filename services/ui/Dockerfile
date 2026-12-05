FROM node:24.15.0-alpine AS build
WORKDIR /app
COPY services/ui/package.json services/ui/package-lock.json ./
RUN npm ci
COPY services/ui/ ./
ARG VITE_DISCUSSION_COLLECTION=0
RUN VITE_DISCUSSION_COLLECTION=$VITE_DISCUSSION_COLLECTION npm run build

FROM nginxinc/nginx-unprivileged:1.28.0-alpine
USER root
RUN apk upgrade --no-cache
USER 101
ENV GATEWAY_URL=http://gateway:8000
COPY services/ui/nginx.conf.template /etc/nginx/templates/default.conf.template
COPY --from=build /app/dist/ /usr/share/nginx/html/
EXPOSE 8080
