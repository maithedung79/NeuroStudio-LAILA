# RFC: Isolated PyTorch CPU & Future GPU Worker Profiles (Web 4 / #111)


Cập nhật GPU: xem [GPU_ACCEPTANCE.md](GPU_ACCEPTANCE.md) cho build targets, readiness nền, máy thuê, bộ nghiệm thu opt-in và phạm vi bằng chứng. Phần số liệu/lộ trình lịch sử bên dưới không thay thế nghiệm thu GPU thật.
## 1. Context & Problem Statement
Multi-tenant LAILA account mode (`--production` / `--worker-socket`) currently runs exclusively with `--profile tabular` (`neurostudio-worker:cpu`), supporting built-in `scikit-learn` models, PCA/t-SNE exploration, and bounded tabular CSV inference inside unprivileged, network-isolated Docker containers.

Enabling arbitrary `torch` / NLP / computer vision workloads on a shared multi-tenant host introduces four categories of risk that cannot simply re-use `--local` process execution:
1. **Arbitrary code execution:** `metric_code`, `loss_code`, and arbitrary TorchScript / Python pickling.
2. **Untrusted network & host-path access:** runtime downloads via `hf_model`, torchvision `pretrained=True`, or host filesystem reads via `pretrained_path`.
3. **Unbounded memory, CPU threads & scratch disk:** PyTorch allocations, OpenMP thread explosion, dataloader worker forks (`pids-limit`), and checkpoint serialization.
4. **Shared GPU contention (future Web 4+):** multi-tenant GPU VRAM exhaustion, driver escape surface, CUDA context initialization latency, and cross-account GPU compute accounting.

## 2. Capability Profile Matrix

| Capability / Constraint | `tabular` (Current Default) | `torch-cpu` (Web 4 Prototype) | `torch-gpu` (Future RFC Target) |
|---|---|---|---|
| Container Isolation | `--network=none`, `--read-only`, `--cap-drop=ALL`, `--security-opt=no-new-privileges`, `--user=65532:65532` | Same mandatory hardening flags | Same hardening + NVIDIA Container Toolkit / CDI (no host Docker socket) |
| Memory / Swap | `--memory=2g --memory-swap=2g` | `--memory=4g --memory-swap=4g` | Host RAM cap + strict per-device VRAM budget (`cuda.set_per_process_memory_fraction`) |
| CPU / Thread Cap | `--cpus=2 --pids-limit=128` | `--cpus=2 --pids-limit=128`, `TORCH_NUM_THREADS=2`, `OMP_NUM_THREADS=2` | Same CPU/PID cap + pinned GPU device ordinal |
| Allowed Backends | `sklearn` only | `sklearn` + built-in `torch` (`tabular`, `sequence_cl`, `sequence_lf`) | `sklearn` + curated `torch` (tabular, 1D seq, vision, NLP/LoRA from pre-mirrored operator volumes) |
| `loss_code` / `metric_code` | **Forbidden** | **Forbidden** (`ISOLATED_UNSAFE_FEATURE` / `DOCKER_TORCH_CPU_ONLY`) | **Forbidden** in multi-tenant mode; only dedicated single-tenant VM / sandbox microVM |
| `hf_model` / `pretrained=True` / `pretrained_path` | **Forbidden** | **Forbidden** (`HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`) | Operator-mirrored read-only cache mount with digest verification only (never user-supplied arbitrary URLs/paths) |
| Image / CIFAR-10 | **Forbidden** | **Forbidden** (too heavy for shared CPU worker) | Allowed on dedicated GPU broker tier with per-account GPU quota ledger |
| Output Wire Files | `TRAIN_FILES` (`pipeline.joblib`, JSONs) | `TRAIN_FILES` + `model.safetensors`, `preprocessor.joblib` | Same + optional quantized inference artifacts |
| Broker Offline Fallback | **Never falls back to web host** (`503 WORKER_UNAVAILABLE`) | **Never falls back to web host** (`503 WORKER_UNAVAILABLE`) | **Never falls back to web host** (`503 WORKER_UNAVAILABLE`) |

## 3. Broker & Wire Contract Changes Implemented in Prototype
1. **`neurostudio.transport`:**
   - `WORKER_PROFILES = ("tabular", "torch-cpu")`
   - `TORCH_CPU_TRAIN_FILES = TRAIN_FILES | {"model.safetensors", "preprocessor.joblib"}`
   - `output_files(kind, profile="tabular")` selects allowed output artifacts per profile.
2. **`neurostudio.docker_worker.validate_task(kind, spec, *, profile="tabular")`:**
   - Preserves identical `tabular` validation by default.
   - When `profile="torch-cpu"`, permits verified `torch` ModelGraph graphs (`tabular`, `sequence_cl`, `sequence_lf`) on Iris/Diabetes/CSV while rejecting `loss_code`, `metric_code`, `hf_model`, `pretrained_path`, `pretrained=True`, `resume`, `image`/`cifar10`, and UMAP.
3. **`neurostudio.broker` (`--profile {tabular,torch-cpu}`):**
   - Keeps all Linux privilege, read-only rootfs, `--network=none`, `--pull=never`, and non-root UID checks unchanged.
   - Passes `NEUROSTUDIO_WORKER_PROFILE=torch-cpu` and offline PyTorch environment flags into container options.
   - Preserves existing `ping` schema (`{"v": 1, "ready": True}` for `tabular`, optional `"profile"` field for non-default profiles).
4. **Worker Image (`packaging/worker/Dockerfile.torch-cpu`):**
   - Hash-locked installation using `src/neurostudio/core-runtime.lock`, `engine-base.lock`, and `torch-cpu.lock --require-hashes`.

## 4. Future GPU Tier (`torch-gpu`) Requirements Before Rollout
1. **CDI Device Injection Only:** Use `--device=nvidia.com/gpu=<slot>` via NVIDIA Container Toolkit; never mount `--privileged` or `/dev/nvidia*` wildcard in privileged mode.
2. **Quota & Accounting:** Separate daily `gpu_seconds` ledger from `cpu_seconds` in `studio.db` (`job_compute`), charged using worker heartbeat windows (`#97`).
3. **Preemption & Fair Queueing:** Enforce max job runtime (e.g. 900s), FIFO per-user concurrency=1 per GPU slot, and automatic orphan container teardown via `io.laila.broker=<id>` reconciliation.
4. **Pre-approved Model Cache:** Any pretrained weights require operator-curated read-only bind mounts with verified SHA-256 manifests (`HF_HUB_OFFLINE=1` kept enabled).

## 5. Rollback & Verification Gate
- Default deployments remain `--profile tabular`. Switching requires rebuilding the worker image and restarting `neurostudio-broker --profile torch-cpu`.
- Regression gates before enabling on production/staging:
  1. `pytest -v tests/test_web4_torch_worker_contract.py tests/test_docker_worker.py tests/test_worker_broker.py`
  2. Linux `cgroup v2` `--require-limits` self-probe passes under `4g` RAM/swap.
  3. Zero host `subprocess.Popen` fallback confirmed when broker socket stops (`503 WORKER_UNAVAILABLE`).

### Reproduce the opt-in CPU container test

On Linux x86-64 with Python 3.12, Docker, uv, and the development dependencies, run
`bash packaging/worker/build.sh torch-cpu`, then
`NEUROSTUDIO_TEST_TORCH_IMAGE=neurostudio-worker:torch-cpu python -m pytest tests/test_web4_torch_worker_contract.py`.
The test uses two disposable accounts and a private broker socket. Only the test client explicitly selects the training prototype. The public web supervisor still enforces the tabular policy. Do not enable production operation unless the separate `--require-limits` probe succeeds on the deployment host.
