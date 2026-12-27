FROM python:3.12-slim AS build
RUN apt-get update && apt-get install -y --no-install-recommends build-essential cmake
WORKDIR /build
COPY requirements.lock .
RUN CMAKE_BUILD_PARALLEL_LEVEL=2 CMAKE_ARGS="-DGGML_NATIVE=OFF" pip wheel --wheel-dir=/wheels -r requirements.lock fastapi uvicorn rapidocr-onnxruntime==1.4.4 pillow llama-cpp-python==0.3.18
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 libgomp1 && rm -rf /var/lib/apt/lists/* && useradd -u 10002 --create-home ai
COPY --from=build /wheels /wheels
RUN pip install --no-index --find-links=/wheels /wheels/*.whl
WORKDIR /app/ai-service
COPY . .
USER ai
ENTRYPOINT ["python","-m","uvicorn","main:app","--host","127.0.0.1","--port","8001","--no-access-log"]
