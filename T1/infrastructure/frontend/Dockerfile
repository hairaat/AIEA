FROM node:20-alpine

WORKDIR /app

COPY ../../frontend/package.json ./package.json
COPY ../../frontend/package-lock.json ./package-lock.json

RUN npm ci

COPY ../../frontend ./frontend

WORKDIR /app/frontend

CMD ["npm", "run", "dev"]
