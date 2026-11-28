FROM node:24-alpine

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci --no-fund --no-audit

COPY . .
# The build typechecks and bundles. A type error fails the image build.
RUN npm run build

EXPOSE 5173
# vite preview serves the production build and proxies /api to the backend (VITE_API_PROXY_TARGET).
CMD ["npm", "run", "preview"]
