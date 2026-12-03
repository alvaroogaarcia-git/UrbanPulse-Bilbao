# Build context: repository root (needs api/user-service.openapi.yaml)
FROM node:22-alpine AS build
WORKDIR /app
COPY services/user-service/package.json ./
RUN npm install --no-audit --no-fund
COPY services/user-service/tsconfig.json ./
COPY services/user-service/src ./src
COPY services/user-service/test ./test
RUN npm run build

FROM node:22-alpine
ENV NODE_ENV=production
WORKDIR /app
COPY services/user-service/package.json ./
RUN npm install --omit=dev --no-audit --no-fund
COPY --from=build /app/dist ./dist
COPY api/user-service.openapi.yaml ./api/user-service.openapi.yaml
USER node
EXPOSE 3001
CMD ["node", "dist/src/index.js"]
