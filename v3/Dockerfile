FROM node:22-bookworm-slim AS build
WORKDIR /app
COPY package*.json ./
RUN npm ci --ignore-scripts --no-fund
COPY tsconfig.json index.html vite.config.ts ./
COPY src ./src
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 libgomp1 && useradd --create-home lab && mkdir /data && chown lab /data
COPY requirements.txt requirements-model.txt ./
RUN pip install --no-cache-dir -r requirements.txt
ARG LOCAL_MODEL=0
RUN if [ "$LOCAL_MODEL" = 1 ]; then pip install --only-binary=:all: --no-cache-dir -r requirements-model.txt; fi
COPY server ./server
COPY data ./data
COPY knowledge ./knowledge
COPY --from=build /app/dist ./dist
ENV DATA_DIR=/data PYTHONUTF8=1
USER lab
EXPOSE 5188
HEALTHCHECK CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5188/api/v3/health', timeout=4)"
CMD ["python","-m","uvicorn","server.main:app","--host","0.0.0.0","--port","5188"]
