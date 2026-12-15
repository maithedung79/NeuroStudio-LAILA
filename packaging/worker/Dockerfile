FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64 AS build
COPY . /wheels/
RUN python -m pip install --no-index --find-links /wheels --require-hashes -r /wheels/requirements.txt && \
    python -m pip install --no-index --no-deps /wheels/neurostudio-*.whl && python -m pip check
FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64
COPY --from=build /usr/local /usr/local
ENV HOME=/tmp PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OPENBLAS_NUM_THREADS=2 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
USER 65532:65532
ENTRYPOINT ["python", "-I", "-m", "neurostudio.worker"]
