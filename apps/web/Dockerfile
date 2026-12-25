FROM node:22-alpine
WORKDIR /app
COPY package*.json ./
RUN npm install --no-audit --no-fund
COPY . .
RUN npm run build && addgroup --system app && adduser --system --ingroup app app && chown -R app:app /app
USER app
EXPOSE 3000
CMD ["npm", "run", "start"]
