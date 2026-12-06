# One image per site (portal or game), built from a staging folder made by site/build.sh:
#   site/build.sh air-pocket && docker build -f site/Dockerfile site/out/air-pocket
# The folder holds default.conf and html/ (games under html/<name>/, the portal at html/).
# Only COPY steps, so multi-arch (amd64 + arm64) builds need no emulation.
FROM nginxinc/nginx-unprivileged:1.28-alpine

COPY default.conf /etc/nginx/conf.d/default.conf
COPY html/ /usr/share/nginx/html/

EXPOSE 8080
