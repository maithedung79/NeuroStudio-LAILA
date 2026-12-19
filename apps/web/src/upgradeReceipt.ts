/** Import is a local comparison, never verification of a release signature. */
export const receiptLimit = 65536;
export type UpgradeReceipt = {
  schema_version: 1; operation_id: string; status: 'verified'; previous_build_id: string;
  build_id: string; profile: 'tabular' | 'analysis' | 'cpu'; engine_ready: true;
  workspace_digest: string; backup_sha256: string; release_sequence: number;
};
const keys = ['schema_version', 'operation_id', 'status', 'previous_build_id', 'build_id',
  'profile', 'engine_ready', 'workspace_digest', 'backup_sha256', 'release_sequence'];
const build = /^[a-zA-Z0-9.+-]{1,120}$/;
const digest = /^[a-f0-9]{64}$/;
export function parseUpgradeReceipt(text: string): UpgradeReceipt {
  if (new TextEncoder().encode(text).byteLength > receiptLimit) throw new Error('RECEIPT_SIZE');
  const value: unknown = JSON.parse(text);
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw new Error('RECEIPT_SCHEMA');
  const data = value as Record<string, unknown>;
  if (Object.keys(data).length !== keys.length || Object.keys(data).some(key => !keys.includes(key)) ||
      data.schema_version !== 1 || data.status !== 'verified' || data.engine_ready !== true ||
      typeof data.operation_id !== 'string' || !/^[a-f0-9]{32}$/.test(data.operation_id) ||
      typeof data.build_id !== 'string' || !build.test(data.build_id) ||
      typeof data.previous_build_id !== 'string' || !build.test(data.previous_build_id) ||
      typeof data.profile !== 'string' || !['tabular', 'analysis', 'cpu'].includes(data.profile) ||
      typeof data.workspace_digest !== 'string' || !digest.test(data.workspace_digest) ||
      typeof data.backup_sha256 !== 'string' || !digest.test(data.backup_sha256) ||
      typeof data.release_sequence !== 'number' || !Number.isSafeInteger(data.release_sequence) || data.release_sequence < 1
  ) throw new Error('RECEIPT_SCHEMA');
  return data as UpgradeReceipt;
}
export type Comparison = 'match' | 'different' | 'unknown';
export function compareUpgradeReceipt(receipt: UpgradeReceipt, actual: {
  buildId?: string; profile?: string | null; workspaceDigest?: string;
}): Record<'build' | 'profile' | 'workspace', Comparison> {
  const compare = (expected: string, observed?: string | null): Comparison =>
    !observed ? 'unknown' : expected === observed ? 'match' : 'different';
  return {build: compare(receipt.build_id, actual.buildId), profile: compare(receipt.profile, actual.profile),
    workspace: compare(receipt.workspace_digest, actual.workspaceDigest)};
}
export async function workspacePathDigest(path: string): Promise<string> {
  const hash = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(path));
  return Array.from(new Uint8Array(hash), byte => byte.toString(16).padStart(2, '0')).join('');
}

/** Fixed placeholders only: never interpolate a user's file name into a shell command. */
export function upgradeGuide(en: boolean): string {
  const powershell = String.raw`& "C:\CAN_DIEN\LAILA cu\.venv\Scripts\python.exe" -I -B "C:\CAN_DIEN\LAILA cu\offline_bootstrap.py" --maintenance`;
  const linux = '"/CAN_DIEN/LAILA cu/.venv/bin/python" -I -B "/CAN_DIEN/LAILA cu/offline_bootstrap.py" --maintenance';
  const vi = `NÂNG CẤP ỨNG DỤNG LAILA NGOẠI TUYẾN
1. Trong trình duyệt: lưu nháp, đợi tác vụ hoàn tất, ghi version/Build ID/profile BỘ CÀI. Profile engine huấn luyện là giá trị riêng, không dùng để đối chiếu gói.
2. Đóng launcher và worker đang dùng kho cũ. Giữ bản cài và kho cũ.
3. Từ bản đã tin cậy: xác minh gói, release.json và release.sig với khóa đã nhận qua kênh tin cậy. Không lấy khóa từ USB đang kiểm tra.
4. Thay TẤT CẢ chỗ CAN_DIEN bên dưới. Các thư mục cha phải có sẵn. Bốn đích phải mới, độc lập và đủ chỗ trên từng ổ.
5. Chạy plan, đọc kế hoạch. Đổi plan thành apply và thêm --confirm khi tự quyết định cài. Công cụ tạo ZIP + SHA-256, cài cạnh, phục hồi vào kho sao chép và kiểm tra loopback. Không train trên kho thật.
6. Chỉ khi stage=ready: tự mở Start Local của bản mới với --data-dir trỏ tới KHO SAO CHÉP. Không chuyển chỗ .venv. Đối chiếu Build ID, profile và đúng kho; thử trên dữ liệu mẫu.
7. Muốn quay lui: dừng bản mới, mở ỨNG DỤNG CŨ + KHO CŨ. Việc mới ở bản sao không tự đồng bộ. Không dùng bản cũ đọc kho đã nâng schema.
8. Nếu bị ngắt, hết đĩa hoặc cài dở: giữ nguyên mọi tệp, đọc status và log riêng. Thực hiện lượt mới với đích mới; không chạy đè hoặc xóa theo journal.
9. Lưu riêng SHA-256 của ZIP sao lưu. receipt.json dùng đối chiếu; journal và log có đường dẫn riêng, không chia sẻ nguyên tệp.
Bản chưa có công cụ: sao lưu + SHA-256, giải nén vào thư mục trống, restore ZIP sang kho MỚI, dùng bản mới mở kho MỚI. OFFLINE_UPGRADE không cho tái dùng .venv/offline-ready cũ.
Đổi môi trường huấn luyện không đổi phiên bản ứng dụng. Khôi phục dữ liệu không phải cập nhật ứng dụng.`;
  const english = `LAILA OFFLINE APPLICATION UPGRADE
1. In the browser: save drafts, wait for jobs, record the current version, Build ID and INSTALLATION profile. The selected training-engine profile is separate and is not used to compare packages.
2. Stop the old launcher and workers. Keep the old installation and workspace.
3. From a trusted installation: verify the package, release.json and release.sig using a previously trusted public key. Never trust a key supplied by the unverified USB package.
4. Replace EVERY CAN_DIEN placeholder below. Parent folders must exist. All four destinations must be new, separate and have enough space on every volume.
5. Run plan and review it. Change plan to apply and add --confirm only when you choose to install. The tool backs up with SHA-256, installs beside the old app, restores a copy and checks loopback. Never train in a real workspace for acceptance.
6. Only at stage=ready: explicitly open the NEW Start Local with --data-dir pointing to the COPIED workspace. Do not move .venv. Compare Build ID, profile and workspace; test with sample data.
7. To roll back: stop the new app and open the OLD APP + OLD WORKSPACE. New work remains in the copy and is not synchronized. Never open a migrated workspace with an old app.
8. If interrupted, out of space or partly installed: keep all files and inspect status/private logs. Retry with NEW destinations; never overwrite or delete according to a journal.
9. Save the backup SHA-256 separately. receipt.json is for comparison; journals and logs contain private paths and must not be shared as-is.
Older versions: back up with SHA-256, extract into an empty folder, restore into a NEW workspace and use the NEW app with that copy. OFFLINE_UPGRADE rejects reuse of the old .venv/offline-ready.
Switching a training environment is separate from updating the app. Restoring data is also separate.`;
  return (en ? english : vi) + `

${en ? 'Commands below are for an initialized TRUSTED ZIP. Start Local must have created its .venv first. The bootstrap provides the app path; commands work outside the install folder without PYTHONPATH.' : 'Lệnh dưới dành cho ZIP ĐÃ TIN CẬY, đã khởi tạo .venv qua Start Local. Bootstrap đặt app path rõ ràng; lệnh dùng được ngoài thư mục cài mà không cần PYTHONPATH.'}
PowerShell:
${powershell} upgrade plan --data-dir "D:\\CAN_DIEN\\Kho cu" --installation "D:\\CAN_DIEN\\LAILA moi" --destination "D:\\CAN_DIEN\\Kho sao chep" --backup "D:\\CAN_DIEN\\Truoc cap nhat.zip" --operation "D:\\CAN_DIEN\\Lan nang cap" --bundle "E:\\CAN_DIEN\\LAILA.zip" --release "E:\\CAN_DIEN\\release.json" --signature "E:\\CAN_DIEN\\release.sig" --trust "C:\\CAN_DIEN\\khoa da tin cay.json" --profile tabular --current-sequence 1

Linux:
${linux} upgrade plan --data-dir "/CAN_DIEN/Kho cu" --installation "/CAN_DIEN/LAILA moi" --destination "/CAN_DIEN/Kho sao chep" --backup "/CAN_DIEN/Truoc cap nhat.zip" --operation "/CAN_DIEN/Lan nang cap" --bundle "/USB_CAN_DIEN/LAILA.zip" --release "/USB_CAN_DIEN/release.json" --signature "/USB_CAN_DIEN/release.sig" --trust "/KHOA_CAN_DIEN/trusted.json" --profile tabular --current-sequence 1

current-sequence: ${en ? 'use the previously verified release sequence; 1 is an example, not a default.' : 'lấy số phát hành đã xác minh; 1 chỉ là ví dụ, không phải giá trị mặc định.'}
PowerShell status / rollback:
${powershell} upgrade status --operation "D:\\CAN_DIEN\\Lan nang cap"
${powershell} upgrade rollback --operation "D:\\CAN_DIEN\\Lan nang cap"
Linux status / rollback:
${linux} upgrade status --operation "/CAN_DIEN/Lan nang cap"
${linux} upgrade rollback --operation "/CAN_DIEN/Lan nang cap"
${en ? 'For an installed wheel/source package, use its trusted Python with -I -B -m neurostudio.maintenance instead of the bootstrap. Older ZIPs without maintenance mode require the manual copy/restore workflow.' : 'Với wheel/mã nguồn đã cài package, dùng Python đã tin cậy với -I -B -m neurostudio.maintenance thay phần bootstrap. ZIP cũ chưa có maintenance dùng quy trình sao chép/restore thủ công.'}
`;
}
