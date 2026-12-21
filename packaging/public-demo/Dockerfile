FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64
WORKDIR /app
COPY . /build
RUN python -m pip install --no-cache-dir --only-binary=:all: --require-hashes \
      -r /build/src/neurostudio/core-runtime.lock -r /build/src/neurostudio/engine-base.lock \
    && python -m pip wheel --no-cache-dir --no-deps --wheel-dir /wheels /build \
    && python -m pip install --no-cache-dir --no-deps /wheels/*.whl && python -m pip check \
    && cp /build/packaging/public-demo/start.py /app/start.py \
    && rm -rf /wheels /build \
    && useradd --uid 1000 --create-home laila \
    && mkdir /app/data && chown laila:laila /app/data
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 \
    NUMEXPR_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 \
    NEUROSTUDIO_STORAGE_BYTES=33554432 NEUROSTUDIO_STORAGE_FILES=1000 \
    NEUROSTUDIO_CPU_SECONDS_DAILY=120 \
    HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 \
    PORT=8080
USER 1000:1000
EXPOSE 8080
CMD ["python", "/app/start.py"]
