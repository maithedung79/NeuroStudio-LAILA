import React from 'react';
import { ShieldCheck } from 'lucide-react';
import type { StudioApi } from './auth/bootstrap/session';
import { getLanguage } from './i18n';

export async function downloadAccountDiagnostics(api: StudioApi) {
  const payload = await api('/account/diagnostics');
  const blob = new Blob([JSON.stringify(payload, null, 2) + '\n'], { type: 'application/json' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = 'laila-account-diagnostics.json';
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1500);
}

export function PrivacyPolicy({
  language,
  compact = false,
}: {
  language?: 'vi' | 'en';
  compact?: boolean;
}) {
  const en = (language ?? getLanguage()) === 'en';
  const sections = en
    ? [
        [
          '1. Per-account workspace & isolation',
          'Each signed-in account has an isolated server workspace anchored to its account identity for active projects, version history, trash, uploaded datasets, training runs, exported bundles, experiment notes, and lesson progress. Data stored earlier in --local mode (ownerless local projects) never appears inside any web account.',
        ],
        [
          '2. Storage, queue, and CPU compute quotas',
          'Default per-account limits are 5 GiB and 20,000 managed files across projects, datasets, runs, exports, and samples, plus up to 3 active/queued jobs scheduled round-robin fairly across accounts, and a configurable rolling CPU time quota. When the CPU time quota is reached, new compute jobs pause until the window resets, while you can still view, edit, and save projects if storage space remains. When storage or file limits are reached, you can still view projects, download existing artifacts, and clean up data, but you must free enough space before saving a new project version or uploading files.',
        ],
        [
          '3. Deletion & permanent closure',
          'You can delete individual items anytime in Account -> Storage (empty trash, clear run history, or remove unreferenced datasets). Closing your account in My account permanently erases your account record, credentials, sessions, projects, history, datasets, experiment notes, and compute logs in one atomic transaction; server files are removed immediately or tracked in pending_removals until cleanup completes.',
        ],
        [
          '4. Administrative backups & recovery',
          'The server operator creates offline, checksummed snapshots for disaster recovery and upgrades. Restoring a backup creates a new directory and invalidates all active sessions and pending email links so users must authenticate again. Administrative backups are retention-managed separately by the operator; requests to close an account after a snapshot are respected upon restore.',
        ],
        [
          '5. Sensitive data advisory & sharing artifacts',
          'This shared learning and experimentation workspace is not intended for sensitive personal, medical, financial, credential, or regulated third-party datasets. Before sharing an A4 experiment report, exploration clusters.csv, or exported Python ZIP (pipeline.joblib / sample.json), review the contents as fitted pipelines and sample rows remain inside.',
        ],
      ]
    : [
        [
          '1. Phạm vi lưu trữ & cô lập theo tài khoản',
          'Mỗi tài khoản có không gian làm việc riêng gắn với mã tài khoản cho dự án, lịch sử phiên bản, thùng rác, bộ dữ liệu tải lên, lượt chạy, gói xuất, sổ thí nghiệm và tiến độ học. Dữ liệu từ chế độ cá nhân (--local, không gắn chủ sở hữu) hoàn toàn tách biệt và không hiển thị trong tài khoản web.',
        ],
        [
          '2. Hạn mức dung lượng, hàng đợi và thời gian CPU',
          'Mặc định mỗi tài khoản có 5 GiB và 20.000 tệp, tối đa 3 tác vụ chờ/chạy điều phối luân phiên công bằng giữa các tài khoản và hạn mức thời gian CPU tích lũy theo cửa sổ trượt do quản trị viên cấu hình. Khi hết thời gian CPU, các tác vụ tính toán mới tạm dừng chờ hồi hạn mức nhưng bạn vẫn có thể xem, chỉnh sửa và lưu dự án nếu còn dung lượng lưu trữ. Khi hết dung lượng hoặc số tệp cho phép, bạn vẫn có thể xem dự án, tải kết quả cũ và dọn dữ liệu, nhưng cần giải phóng đủ chỗ trước khi lưu phiên bản mới.',
        ],
        [
          '3. Quy trình xóa dữ liệu & đóng tài khoản vĩnh viễn',
          'Bạn có thể dọn thùng rác, xóa lịch sử chạy hoặc xóa dữ liệu không dùng trong Tài khoản -> Dung lượng. Khi chọn Đóng tài khoản (close-account), toàn bộ thông tin đăng nhập, phiên, dự án, lịch sử, bộ dữ liệu, ghi chú và nhật ký CPU được xóa khỏi cơ sở dữ liệu trong một giao dịch nguyên tử; tệp vật lý trên đĩa được xóa ngay hoặc theo dõi qua pending_removals cho tới khi xóa sạch.',
        ],
        [
          '4. Chính sách sao lưu quản trị',
          'Người vận hành máy chủ thực hiện sao lưu ngoại tuyến có kiểm tra SHA-256 để phục hồi sự cố và nâng cấp. Khi khôi phục bản sao lưu, hệ thống luôn vô hiệu hóa mọi phiên đăng nhập và liên kết email cũ. Bản sao lưu quản trị tuân theo chu kỳ lưu giữ nội bộ; các yêu cầu đóng tài khoản phát sinh sau thời điểm sao lưu sẽ được xử lý trước khi mở lại truy cập.',
        ],
        [
          '5. Khuyến cáo dữ liệu nhạy cảm & khi chia sẻ kết quả',
          'Không tải lên dữ liệu cá nhân nhạy cảm, hồ sơ y tế, tài chính, bí mật hoặc dữ liệu bên thứ ba chưa được phép. Trước khi chia sẻ báo cáo A4, tệp clusters.csv hoặc gói Python đã xuất (pipeline.joblib / sample.json), hãy rà soát lại vì một số giá trị mẫu hoặc phân loại đã fit có thể nằm trong tệp.',
        ],
      ];

  return (
    <div className={compact ? 'privacy-policy compact' : 'privacy-policy'}>
      {!compact && (
        <div className="callout">
          <ShieldCheck size={18} />
          <span>
            {en
              ? 'Summary of how Neuro Studio LAILA stores, isolates, quotas, backs up, and deletes your account data.'
              : 'Tóm tắt cách Neuro Studio LAILA lưu trữ, cô lập, giới hạn tài nguyên, sao lưu và xóa dữ liệu tài khoản của bạn.'}
          </span>
        </div>
      )}
      {sections.map(([title, body]) => (
        <section className="card privacy-section" key={title}>
          <h3>{title}</h3>
          <p>{body}</p>
        </section>
      ))}
    </div>
  );
}
