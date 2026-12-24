# Multi-stage: build the Vite app with Node, serve the static dist with nginx.
FROM node:20-alpine AS build
WORKDIR /app
COPY package.json ./
# No lockfile committed; install then build. (npm ci needs a lockfile.)
RUN npm install
COPY . .
RUN npm run build

FROM nginx:alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
# The entrypoint writes config.js from $SPARQL_ENDPOINT at container start, so the
# endpoint changes per environment (local vs VM) by editing .env and recreating the
# container — no image rebuild.
COPY docker-entrypoint.sh /docker-entrypoint-malipo.sh
RUN chmod +x /docker-entrypoint-malipo.sh
EXPOSE 80
ENTRYPOINT ["/docker-entrypoint-malipo.sh"]
