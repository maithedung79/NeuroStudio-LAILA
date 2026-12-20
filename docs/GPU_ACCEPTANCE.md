# Build và nghiệm thu GPU trên máy thuê

Kết quả phần cứng mới nhất: [native NVIDIA/Windows ngày 20/12/2026](GPU_NATIVE_ACCEPTANCE_20261220.md)
đạt 8/8 bài trên RTX 3050 Laptop 4 GiB, CUDA 11.8, mã `4ceb0d5`.
Các phần nghiệm thu Linux/container/nhiều account và vendor khác bên dưới vẫn cần máy thật.

Bộ công cụ này chuẩn bị nghiệm thu có thể tái hiện; **chỉ báo cáo từ lần chạy phần cứng thật mới xác nhận cấu hình đã đạt**. Cloud CPU không chứng minh CUDA/ROCm/XPU/MPS hoạt động. Không cần sở hữu máy GPU: thuê VM/bare-metal Linux có GPU, quyền Docker, driver và CDI. GPU thuộc máy chạy worker; trình duyệt có thể chạy trên máy CPU.

## 1. Chọn máy

- Bắt đầu bằng NVIDIA: một GPU 16–24 GiB VRAM, RAM host tối thiểu 16 GiB, đĩa trống khoảng 80 GiB. VM/bare-metal phải cho phép cgroup v2 và Docker device/CDI. Một container notebook hoặc dịch vụ chỉ cho chạy container con hạn chế thường không đủ.
- Cài driver NVIDIA phù hợp, NVIDIA Container Toolkit/CDI theo tài liệu nhà cung cấp. Không cấp `--privileged`, không mount Docker socket vào web/worker và không dùng selector `all`.
- ROCm: Linux/card/driver được bản Torch ROCm 6.4 hỗ trợ. XPU: Intel GPU/driver được Torch 2.8 hỗ trợ. Loader Level Zero có trong recipe, **Intel userspace GPU driver tương thích phải được CDI cung cấp hoặc nằm trong runtime base do operator kiểm tra**. Một loader đơn lẻ không phải driver.
- MPS dùng native macOS Apple Silicon, không Docker Linux. AMD Windows/DirectML chưa được triển khai.
- Chỉ dùng host GPU dành riêng cho thử nghiệm. Bộ nghiệm thu chủ động hủy job, crash broker và dọn container của lần chạy; không chạy cạnh dịch vụ production.

## 2. Lấy đúng mã và chuẩn bị host

Audit một SHA đầy đủ 40 ký tự rồi checkout detached vào SHA đó. Dùng kho tạm, không chép dữ liệu hoặc secrets production. Script nghiệm thu từ chối checkout dirty/sai SHA và Docker daemon ở máy khác.

```bash
git clone https://github.com/maithedung79/NeuroStudio-LAILA.git
cd NeuroStudio-LAILA
git checkout --detach SHA_DA_REVIEW
uv sync --locked --extra engine --extra dev --extra gpu-broker
```

Chạy bằng user non-root có quyền Docker local. Toàn bộ môi trường host ở bước này không cần Torch; Torch được cài trong image. Dành riêng một thư mục socket do user broker sở hữu, mode 0700; các broker dùng chung GPU phải dùng chung thư mục khóa. CDI JSON/YAML phải do root/operator sở hữu và không writable bởi group/others. Docker daemon phải được cấu hình đọc đúng các thư mục CDI đó.

Riêng bộ nghiệm thu đối soát PID/context yêu cầu daemon Docker local rootful để `.State.Pid` thuộc cùng namespace với `/proc` của runner. Script từ chối daemon remote/rootless thay vì suy đoán PID. User operator, broker và worker vẫn non-root; không cấp privileged cho container. Đây là phạm vi bằng chứng của harness, không thay đổi khả năng vận hành rootless của sản phẩm khi host có cgroup delegation phù hợp.

Gói Server Linux mới mang thêm PyYAML theo `gpu-broker.lock` trong wheelhouse để broker đọc CDI YAML khi cài offline. Web production vẫn phải chạy bằng user không có quyền Docker; chỉ tiến trình broker riêng được giữ quyền này. Gói Server không mang wheel GPU hay cấp thêm quyền cho web.

## 3. Build một runtime cho một node

Xem plan trước, không tải wheel:

```bash
bash packaging/worker/build.sh auto --plan
bash packaging/worker/build.sh cuda --plan
```

Các target và tag:

| Target | Tag | Runtime |
| --- | --- | --- |
| `cpu` | `neurostudio-worker:cpu` | tabular/sklearn, default |
| `torch-cpu` | `neurostudio-worker:torch-cpu` | Torch CPU |
| `cuda` | `neurostudio-worker:torch-cuda` | Torch 2.8 CUDA 12.8 |
| `cuda-legacy` | `neurostudio-worker:torch-cuda-legacy` | Torch 2.7.1 CUDA 11.8 |
| `rocm` | `neurostudio-worker:torch-rocm` | Torch 2.8 ROCm 6.4 |
| `xpu` | `neurostudio-worker:torch-xpu` | Torch 2.8 XPU |

```bash
uv run --no-sync --with pip==25.1.1 python packaging/worker/build.py cuda
# Máy AMD/Intel: thay cuda bằng rocm/xpu.
```

`auto` ưu tiên vendor của CDI, dùng thông tin NVIDIA để chọn CUDA/legacy. Nếu có nhiều vendor phải chọn `--gpu-device` hoặc target rõ. Không có GPU thì chọn Torch CPU; selector đã ghim mà không tồn tại sẽ lỗi, không âm thầm chọn CPU. Không nhận MPS/Windows/ARM vào Docker builder.

Mỗi image chỉ có một bản Torch. Python wheels được tải riêng bằng locks/hash chính thức, rồi cài `--no-index` trong build; hai domain Torch được xử lý cùng tên wheel URL-encoded, giữ hash/markers. GPU recipe tải thư viện OS có kiểm chữ ký từ Debian trong bước riêng có mạng; pip install không có mạng. Image ghi danh sách package OS ở `/usr/local/share/neurostudio-os-packages.txt`. Sau build, pin image ID/digest khi triển khai và ghi nó trong báo cáo. Không coi phiên bản package OS từ apt là lock bất biến giữa hai ngày build.

`--runtime-base IMAGE@sha256:...` cho phép operator cung cấp base Python 3.12 có Intel userspace driver tương thích. Không nhận tag base trôi nổi. Kiểm tra import ở build chỉ chứng minh wheel/OS library nạp được; startup strict và nghiệm thu mới kiểm kernel/driver thật. Không cài wheel GPU vào venv CPU để giả lập phần cứng.

Builder kiểm dung lượng trước tải: GPU cần 30 GiB, ROCm 45 GiB trống; CPU 4 GiB, Torch CPU 6 GiB. Runtime Docker có thể tạo thêm bản sao layer, đặc biệt driver lưu trữ `vfs`. Dùng máy thuê lớn hơn thay vì bỏ kiểm tra giới hạn.

## 4. Nghiệm thu broker GPU thật

Ví dụ NVIDIA, thay SHA và CDI selector bằng giá trị đã kiểm tra:

```bash
uv run --no-sync python tests/ops/gpu_acceptance.py \
  --commit SHA_DA_REVIEW \
  --image neurostudio-worker:torch-cuda \
  --backend cuda --gpu-device 'nvidia.com/gpu=TEN_THIET_BI_CDI' \
  --memory-mib 1024 --dedicated-host \
  --report-dir work/gpu-report-lan-1
```

Với ROCm/XPU dùng backend `rocm`/`xpu` và selector tương ứng `amd.com/gpu=...`/`intel.com/gpu=...`. Chọn thư mục report mới cho mỗi lần; `--cdi-dir` lặp lại nếu không dùng `/etc/cdi`, `/var/run/cdi`.

Bộ kiểm tra luôn dùng `torch-gpu` và `--require-limits`; không có cờ bỏ strict. Các ca bắt buộc:

1. Kernel GPU forward/backward, backend và build identity của image khớp checkout, cgroup CPU/RAM/PID/no-swap thực sự được xác minh.
2. Hai tài khoản train ModelGraph MLP bằng hai CSV tổng hợp riêng; manifest phải ghi đúng GPU, safetensors thực được xuất, truy cập chéo bị từ chối và ledger GPU được tính.
3. Timeout và cancel sau khi đã nhận device event của mô hình GPU, dọn container và PID/context.
4. Crash/restart broker trong lúc GPU model đang chạy, thu hồi container cũ; shutdown sạch không để worker sống sót.
5. Vượt budget 128 MiB bằng allocation được giới hạn kích thước, nhận exit 79 thay vì host OOM. CUDA/HIP có allocator cap, XPU dùng watchdog; không phải hard VRAM partition và có thể overshoot.
6. Heartbeat dừng job khi hết quota GPU, admission 429, idempotency, tài khoản khác độc lập và window reset.

`acceptance.json` chỉ `passed` khi pytest exit 0, đủ ca, không lỗi/fail/skip và cleanup thành công. `hardware.json`, `pytest.log`, `junit.xml`, `resources.jsonl` ghi bằng chứng. Script timeout/ngắt sẽ dọn các broker/container đã journal; không quét/xóa workload khác. Không cộng unit test fake GPU vào kết quả này. Report chứa metadata máy/GPU, giữ artifact riêng, không đưa secrets hay dữ liệu thật vào lần nghiệm thu.

Nếu strict startup thất bại do Docker/cgroup/CDI/driver, báo cáo thất bại là đúng. Sửa cấu hình host rồi chạy lại trong thư mục report mới; không đổi cờ để biến failure thành pass.

## 5. Readiness và khôi phục

Broker GPU probe kernel lúc startup và trước mỗi job; probe nền mặc định 15 giây, chỉ chạy khi lấy được slot giữa các job. `--gpu-health-seconds` nhận 5..300 giây. Dashboard đọc cache, không chờ kernel probe. Nếu probe thắng slot sau ping, client giữ job queued để scheduler thử lại; không gửi dữ liệu trước ACK. Health lỗi thì ready false, không chuyển CPU. Probe cleanup lỗi chặn probe mới cho đến khi dọn được orphan.

Container được gắn nhãn theo GPU identity. Sau khi lấy khóa GPU, broker thu hồi orphan của slot trước khi probe, kể cả broker trước dùng socket khác. Chỉ dùng cùng thư mục khóa cho các broker chia sẻ GPU. Shutdown đợi probe đang chạy dọn xong trước khi nhả khóa; SIGKILL cần lần restart tiếp theo reconcile.

Rollback: dừng broker, xác nhận không còn container nhãn riêng, quay lại image/commit đã nghiệm thu. Giữ nguyên kho và ledger; không sửa job GPU queued thành CPU. Gửi lại job mới sau khi operator đổi profile.

## 6. Workflow và native backends

`.github/workflows/gpu-acceptance.yml` chỉ manual trên workflow main, runner operator gắn nhãn `neurostudio-gpu`, environment `gpu-acceptance`. Operator cấu hình required reviewer cho environment và runner ephemeral, không đặt secrets production. Workflow chỉ chấp nhận SHA đã thuộc lịch sử main trước khi đụng Docker; không tự chạy mã PR/fork chưa tin cậy. Khi WIP chưa merge, chạy CLI trên máy thuê sau khi tự audit SHA; không nới gate workflow. Chưa thuê máy hoặc chạy workflow này trong Cloud CPU.

Native macOS/Windows không chạy broker Docker Linux. Sau khi cài đúng lock vào venv native riêng, chạy:

```bash
# mps trên Apple Silicon; Windows dùng xpu hoặc cuda.
uv run --no-sync python tests/ops/native_gpu_acceptance.py \
  --commit SHA_DA_REVIEW --backend mps --report-dir work/native-mps-lan-1
```

Báo cáo native chỉ chứng minh kernel + ModelGraph MLP/1D đã thử, không phải quota/container production hay toàn bộ Task Studio. Chưa chạy GPU thực thì ma trận vendor/OS vẫn ghi **chưa nghiệm thu**. GPU web production hiện giới hạn dữ liệu bảng/chuỗi 1D; ảnh/audio/NLP không tự được mở chỉ nhờ bộ công cụ này.
# Người thử có Windows/NVIDIA, không cần cài môi trường phát triển

Workflow **Windows NVIDIA test bundle** tạo artifact `LAILA-NVIDIA-Test-Windows-x64`.
Tải artifact ZIP của đúng commit, gửi nguyên ZIP cho người thử. Họ giải nén toàn bộ
và bấm `Run-NVIDIA-Test.bat`; hướng dẫn tiếng Việt nằm trong `README-VI.txt`.

Gói kèm Python x64, uv và bộ cài Visual C++ chính thức, xác minh SHA256.
Thư viện ứng dụng/PyTorch/CUDA tự cài vào môi trường riêng bằng locks có hash;
cần Internet lần đầu, tối thiểu 18 GiB trống trên ổ làm việc. Không cần Git, Node,
CUDA Toolkit, Docker hoặc WSL. Không tự thay driver/reboot; Visual C++ nếu thiếu
có thể yêu cầu người thử chấp nhận UAC. Chọn ổ khác bằng
`Run-NVIDIA-Test.bat --work-dir D:\LailaGpu`; nhiều GPU dùng `--device-index N`
(thứ tự PCI bus; mỗi lần chỉ chứng nhận card được chọn).

Báo cáo JSON/HTML/logs và ZIP được giữ kể cả lỗi setup/driver. Người thử gửi ZIP
trong `Reports`, không cần gửi lại các GB thư viện. Log có thể chứa đường dẫn
tên tài khoản; chương trình không tự tải báo cáo lên đâu. Nếu bootstrap không
khởi động, xem `Reports/launcher-error.txt` hoặc thông báo trên cửa sổ.

Các bài native: CUDA FP32 forward/backward đối chiếu CPU, MLP/1D, AMP trên SM>=7.0,
inference/holdout/export độc lập, cancel/timeout worker, allocator budget/OOM giới hạn,
CUDA sau các bài lỗi. Bài bộ nhớ cap 256 MiB, cấp tối đa 384 MiB nếu cap không hoạt động;
không phải stress test hay hard VRAM partition. Không nghiệm thu broker/Docker/nhiều account,
Task Studio ảnh/audio/NLP hoặc các vendor khác bằng gói này.

`PASSED` chỉ khi đủ các bài bắt buộc; `NOT_TESTED` là chưa chạy được GPU,
`FAILED` là bài GPU có lỗi. `--setup-check-only` phục vụ Windows CI luôn ghi
`NOT_TESTED`, không được tính là hardware acceptance. CI chạy BAT thật với đường dẫn
có dấu, khoảng trắng, `! & ()`, môi trường Python/uv thừa kế và ZIP bị hỏng.

Dựng lại từ checkout sạch (build web trước nếu có sửa frontend):

```bash
uv build --wheel --out-dir work/nvidia-wheel
uv run --no-project --python 3.12 python scripts/build_windows_gpu_test.py \
  --wheel work/nvidia-wheel/neurostudio-0.0.1b1-py3-none-any.whl --output-dir work/nvidia-bundle
```

Builder kiểm wheel trùng nội dung source và commit sạch, tải runtime theo hash
đã pin, tạo manifest hash tất cả file và SHA256 cho ZIP. Không tải GPU wheels trên
máy dựng; không dùng `--allow-dirty` cho bản gửi người thử.

## Người thử có Linux/NVIDIA

Workflow **Linux NVIDIA test bundle** tạo artifact `LAILA-NVIDIA-Test-Linux-x64`.
Giải nén toàn bộ ZIP, mở Terminal tại thư mục có script rồi chạy:

```bash
bash Run-NVIDIA-Test.sh
# Chọn ổ khác nếu cần:
bash Run-NVIDIA-Test.sh --work-dir /mnt/data/laila-gpu
```

Gói kèm Python/uv, không phụ thuộc Python/Git/Node, CUDA Toolkit hoặc Docker trên máy.
Cần Linux x86_64/glibc >=2.28, driver NVIDIA hoạt động, Internet lần đầu và **30 GiB**
trống trên ổ làm việc. Bản này dành cho native NVIDIA, không cho ARM/Jetson, musl/Alpine,
AMD/Intel hoặc nghiệm thu broker/container. Môi trường mặc định ở
`${XDG_DATA_HOME:-$HOME/.local/share}/laila/nvidia-test`; không dùng sudo/apt/dnf,
không đổi driver/PATH/Python hệ thống, không reboot. Thư viện nền như glibc/libstdc++/libgcc
nếu máy tối giản còn thiếu phải do quản trị viên cài theo distro. CUDA wheels đã mang
các thư viện CUDA cần thiết. Runtime tự chọn CUDA 12.8 (Linux driver >=570.26, SM>=7.5)
hoặc legacy 11.8 (>=520.61.05); Blackwell cần 12.8. Không tải GPU wheels nếu thiếu driver.

Dùng cùng tám ca GPU với Windows và cùng báo cáo JSON/HTML/log/ZIP. Chạy được trên máy
không có GUI; gửi lại ZIP trong `Reports`. Launcher kiểm SHA256 toàn gói trước khi chạy,
khôi phục quyền execute bị ZIP làm mất, loại các đường dẫn loader Conda/CUDA thừa kế.
Không tự remount ổ `noexec` hay đổi quyền thiết bị để chữa lỗi. Nếu Python chưa chạy được,
có `Reports/launcher-error.txt`/JSON/HTML; ZIP fallback chỉ có khi máy đã có lệnh `zip`.

Runner Linux dùng process groups và parent-death signal cho supervisor → case → worker,
để mất supervisor không giữ tiến trình GPU con. Timeout/cancel vẫn phải được nghiệm thu
trên card thật. Mỗi GPU theo `--device-index N`/PCI bus cần lượt báo cáo riêng.
Linux giữ nguyên `CUDA_VISIBLE_DEVICES`/thứ tự của GPU đã được scheduler/operator cấp;
ordinal chỉ tính trong mask. Không suy khả năng card được mask từ một card khác trong
nvidia-smi; Torch kernel/manifest xác nhận thiết bị thực. Có thể dùng `--profile cuda-legacy`
cho card cũ trong mask nếu auto chưa khớp kiến trúc. Không đổi mask để tiếp cận GPU khác.
`--setup-check-only` luôn NOT_TESTED, không được tính là GPU pass.

CI tải lại chính artifact và chạy SH thật trên Ubuntu 22.04/24.04: cài mới, dùng cache,
đường dẫn có dấu/khoảng trắng/ký tự đặc biệt, biến môi trường thừa kế, mất executable bits,
thiếu driver, ZIP bị sửa, checksum/file ẩn và báo cáo lỗi. Unit Linux còn kiểm timeout
thu hồi cây tiến trình và child bị dừng khi supervisor bị kill. Windows CI được chạy lại
vì hai gói chia sẻ bootstrap ở `packaging/nvidia-test/bootstrap.py` và GPU runner.

Build từ checkout sạch:

```bash
uv build --wheel --out-dir work/nvidia-wheel
uv run --no-project --python 3.12 python scripts/build_linux_gpu_test.py \
  --wheel work/nvidia-wheel/neurostudio-0.0.1b1-py3-none-any.whl --output-dir work/nvidia-linux
```

## Chẩn đoán lần đầu import Torch chậm

Một báo cáo Windows thực trên RTX 3050 Laptop 4 GiB/driver 552.27 đã cài đủ
Torch 2.7.1+cu118/vision 0.22.1+cu118 và pip check đạt, nhưng bị guard 120 giây
dừng trong lệnh import Torch/vision. Báo cáo đó là NOT_TESTED, không có CUDA
kernel/training nào đã chạy; log cũ chưa chỉ ra module/DLL nào bị chậm.
Không kết luận lỗi card/driver, antivirus hay paging từ log rỗng đó.

Bootstrap nay dành tối đa 600 giây cho lần import đầu, hỗ trợ
`--import-timeout-seconds 1200` (giới hạn 60..1800). Probe unbuffered ghi riêng
các bước Python started → torch → torchvision, import timing, stack trace mỗi
30 giây và RAM/commit Windows trước import vào `torch-probe.json`/`torch-import.log`.
Timeout vẫn NOT_TESTED và giữ bước dừng; dependencies cài thành công được ghi riêng.

Tên môi trường dựa trên dependency locks thay vì app build. Tự nhận các venv cũ
trong đúng thư mục làm việc khi metadata Torch/vision khớp locks, không import DLL
để dò, không di chuyển/xóa venv. Cài theo locks/hash và pip check vẫn được thực hiện
trước probe; nhận diện metadata không phải xác minh package hoặc GPU. Nếu CUDA wheels
đã có, guard dung lượng yêu cầu 2 GiB cho cập nhật/log thay vì đòi lại 18/30 GiB;
venv mới vẫn dùng guard đầy đủ. Khóa OS giữ môi trường không bị hai lượt test sửa cùng lúc.

Windows CI có job cài/nạp đúng CUDA 11.8 wheels thật hai lần trên CPU runner, kiểm
import/diagnostics/cache nhưng luôn NOT_TESTED cho GPU. Có thể tự chạy phần này bằng
`Run-NVIDIA-Test.bat --runtime-check-only --profile cuda-legacy`;
Linux cũng nhận cờ tương tự. Không dùng runtime-only hoặc setup-only để nghiệm thu CUDA.
Không commit ZIP/log thô của người thử vì có thể chứa đường dẫn tài khoản.
