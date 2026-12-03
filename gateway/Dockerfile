# Build context: repository root (serves api/*.openapi.yaml in the unified Swagger UI)
FROM node:22-alpine AS build
WORKDIR /app
COPY gateway/package.json ./
RUN npm install --no-audit --no-fund
COPY gateway/tsconfig.json ./
COPY gateway/src ./src
COPY gateway/test ./test
RUN npm run build

FROM node:22-alpine
ENV NODE_ENV=production \
    API_SPECS_DIR=/app/api
WORKDIR /app
COPY gateway/package.json ./
RUN npm install --omit=dev --no-audit --no-fund
COPY --from=build /app/dist ./dist
COPY api ./api
USER node
EXPOSE 8080
CMD ["node", "dist/src/index.js"]
