# frontend — build Vite (React) thành file tĩnh, phục vụ bằng nginx không root, cổng 5173.
# Build context = thư mục frontend/. /api được nginx chuyển sang host `backend:8000` (docker compose).
FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build

FROM nginx:1.27-alpine AS runtime
COPY nginx.conf /etc/nginx/nginx.conf
COPY --from=build /app/dist /usr/share/nginx/html
RUN chown -R nginx:nginx /usr/share/nginx/html
USER nginx
EXPOSE 5173
HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
    CMD wget -qO- http://127.0.0.1:5173/healthz || exit 1
CMD ["nginx", "-g", "daemon off;"]
