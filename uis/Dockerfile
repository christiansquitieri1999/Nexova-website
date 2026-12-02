FROM node:22-alpine

WORKDIR /app

COPY website/package.json website/package-lock.json ./website/
COPY backoffice/package.json backoffice/package-lock.json ./backoffice/

RUN npm --prefix website ci \
    && npm --prefix backoffice ci

COPY website ./website
COPY backoffice ./backoffice

EXPOSE 3000 3001

CMD ["sh", "-c", "npm --prefix /app/website run dev -- --hostname 0.0.0.0 --port 3000 & website_pid=$!; npm --prefix /app/backoffice run dev -- --hostname 0.0.0.0 --port 3001 & backoffice_pid=$!; trap 'kill \"$website_pid\" \"$backoffice_pid\" 2>/dev/null' INT TERM; wait \"$website_pid\" \"$backoffice_pid\""]
