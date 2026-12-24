#!/bin/sh
# Generate the runtime config, then start nginx.
#
# If API_ENDPOINT is set, it is used verbatim. If it is NOT set, config.js is written
# with an empty value, which makes the app auto-detect the gateway as
# http://<the-host-that-served-this-page>:8090 (see src/sparql.js). So on a server,
# opening http://<public-ip>:8088 just works — only set API_ENDPOINT when the gateway
# lives on a different host/port than the dashboard.
set -eu

ENDPOINT="${API_ENDPOINT:-}"

cat > /usr/share/nginx/html/config.js <<EOF
window.MALIPO = { apiEndpoint: "${ENDPOINT}" };
EOF

if [ -n "${ENDPOINT}" ]; then
  echo "malipo-dashboard: gateway API -> ${ENDPOINT}"
else
  echo "malipo-dashboard: gateway API -> auto-detect (same host as page, :8090)"
fi

exec nginx -g 'daemon off;'
