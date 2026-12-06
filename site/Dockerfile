# One image per site (portal or game), built from a staging folder made by site/build.sh:
#   site/build.sh air-pocket && docker build -f site/Dockerfile site/out/air-pocket
# The folder holds default.conf.template and html/ (games under html/<name>/, the portal at html/).
# Only COPY steps, so multi-arch (amd64 + arm64) builds need no emulation.
FROM nginxinc/nginx-unprivileged:1.28-alpine

# The entrypoint exports the pod's DNS servers as NGINX_LOCAL_RESOLVERS and renders
# /etc/nginx/templates/*.template into /etc/nginx/conf.d/ (an emptyDir in the cluster).
ENV NGINX_ENTRYPOINT_LOCAL_RESOLVERS=1

COPY default.conf.template /etc/nginx/templates/default.conf.template
COPY html/ /usr/share/nginx/html/

EXPOSE 8080
