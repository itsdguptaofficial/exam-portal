# Minimal hardened Node.js 20 runner (non-root user 65534:65534)
FROM node:20-alpine

ENV HOME=/tmp \
    NODE_ENV=production

USER 65534:65534
WORKDIR /tmp

CMD ["node"]
