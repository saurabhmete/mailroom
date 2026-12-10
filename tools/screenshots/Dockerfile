# A throwaway headless browser for looking at the real app. Built from the official Node image plus Alpine's own
# chromium package (no third-party browser image). Run it on the app's Docker network, see README in this folder.
FROM node:22-alpine
RUN apk add --no-cache chromium font-noto
WORKDIR /shots
RUN npm init -y >/dev/null && npm install --no-audit --no-fund playwright-core
COPY shoot.mjs .
CMD ["node", "shoot.mjs"]
