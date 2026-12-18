import React, {useEffect, useRef, useState} from 'react';
import type {SystemStatus} from './types';
import {getLanguage} from './i18n';
import {compareUpgradeReceipt, parseUpgradeReceipt, receiptLimit, upgradeGuide, workspacePathDigest} from './upgradeReceipt';
import type {UpgradeReceipt} from './upgradeReceipt';

export function UpgradeGuide({system, activeJobs}: {system: SystemStatus; activeJobs?: number}) {
  const en = getLanguage() === 'en';
  const [receipt, setReceipt] = useState<UpgradeReceipt | null>(null);
  const [workspaceDigest, setWorkspaceDigest] = useState<string>();
  const [error, setError] = useState(false);
  const [copyFailed, setCopyFailed] = useState(false);
  const [copied, setCopied] = useState(false);
  const generation = useRef(0);
  const guideRef = useRef<HTMLTextAreaElement>(null);
  const guide = upgradeGuide(en);
  const unknown = en ? 'Unknown' : 'Chưa xác định';
  useEffect(() => {
    let cancelled = false;
    setWorkspaceDigest(undefined);
    if (system.data_directory) void workspacePathDigest(system.data_directory)
      .then(value => { if (!cancelled) setWorkspaceDigest(value); }).catch(() => {});
    return () => { cancelled = true; };
  }, [system.data_directory]);
  useEffect(() => () => { generation.current++; }, []);
  async function readReceipt(file?: File) {
    const request = ++generation.current;
    setReceipt(null); setError(false);
    if (!file) return;
    try {
      if (file.size > receiptLimit) throw new Error('RECEIPT_SIZE');
      const parsed = parseUpgradeReceipt(await file.text());
      if (request === generation.current) setReceipt(parsed);
    } catch { if (request === generation.current) setError(true); }
  }
  async function copy() {
    setCopied(false); setCopyFailed(false);
    try {
      if (!navigator.clipboard?.writeText) throw new Error('CLIPBOARD');
      await navigator.clipboard.writeText(guide);
      setCopied(true);
    } catch {
      setCopyFailed(true);
      guideRef.current?.focus(); guideRef.current?.select();
    }
  }
  function download() {
    const url = URL.createObjectURL(new Blob([guide], {type: 'text/plain;charset=utf-8'}));
    const anchor = document.createElement('a');
    anchor.href = url; anchor.download = `laila-upgrade-${en ? 'en' : 'vi'}.txt`; anchor.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  const comparison = receipt ? compareUpgradeReceipt(receipt, {buildId: system.build?.build_id,
    profile: system.installation_profile, workspaceDigest}) : null;
  const label = (value: string) => value === 'match' ? (en ? 'Matches' : 'Khớp') :
    value === 'different' ? (en ? 'Different — stop and check' : 'Khác — dừng và kiểm tra') : unknown;
  return <section className="card upgrade-guide" aria-labelledby="upgrade-guide-heading">
    <h2 id="upgrade-guide-heading">{en ? 'Update the application safely' : 'Nâng cấp ứng dụng an toàn'}</h2>
    <p>{en ? 'Updating the app, switching the training environment and restoring data are three separate actions. This guide prepares an offline upgrade; it does not execute commands.' :
      'Cập nhật ứng dụng, chuyển môi trường huấn luyện và khôi phục dữ liệu là ba việc riêng. Hướng dẫn này giúp chuẩn bị nâng cấp ngoại tuyến.'}</p>
    <dl>
      <dt>{en ? 'Running version' : 'Phiên bản đang chạy'}</dt><dd>{system.version || unknown}</dd>
      <dt>Build ID</dt><dd><code>{system.build?.build_id || unknown}</code></dd>
      <dt>{en ? 'Installation profile' : 'Profile bộ cài'}</dt><dd>{system.installation_profile || (en ? 'Installation profile unknown' : 'Chưa xác định profile bộ cài')}</dd>
      <dt>{en ? 'Selected training environment' : 'Môi trường huấn luyện đang chọn'}</dt><dd>{system.engine_profile || unknown}</dd>
      <dt>{en ? 'Tasks' : 'Tác vụ'}</dt><dd>{activeJobs === undefined ? unknown : activeJobs ? (en ? `${activeJobs} active — wait before stopping` : `${activeJobs} đang hoạt động — đợi trước khi thoát`) :
        (en ? 'No active tasks reported. Save drafts before closing.' : 'Chưa ghi nhận tác vụ đang hoạt động. Lưu nháp trước khi đóng.')}</dd>
    </dl>
    <p>{en ? 'Keep the old app and old workspace together. Install beside them and open only a restored copy with the new version. New work in the copy is not synchronized back.' :
      'Giữ cặp ứng dụng cũ và kho cũ. Cài bản mới cạnh bên và chỉ mở kho sao chép bằng bản mới. Việc mới trong bản sao không tự đồng bộ về kho cũ.'}</p>
    <details>
      <summary>{en ? 'Before closing: checklist and offline commands' : 'Trước khi thoát: việc cần chuẩn bị và lệnh ngoại tuyến'}</summary>
      <p>{en ? 'Save this text before stopping the launcher. It contains fixed placeholders and no private workspace paths.' :
        'Lưu hướng dẫn này trước khi dừng launcher. Văn bản dùng chỗ trống cần điền, không chứa đường dẫn kho riêng.'}</p>
      <div className="row wrap">
        <button type="button" className="secondary" onClick={download}>{en ? 'Save offline guide' : 'Lưu hướng dẫn ngoại tuyến'}</button>
        <button type="button" className="secondary" onClick={() => void copy()}>{en ? 'Copy guide' : 'Sao chép hướng dẫn'}</button>
        <a className="secondary" href="/upgrade-guide.txt" download>{en ? 'Bilingual text included in the installer' : 'Văn bản song ngữ đi kèm bộ cài'}</a>
      </div>
      {copied && <p role="status">{en ? 'Copied' : 'Đã sao chép'}</p>}
      {copyFailed && <p role="status">{en ? 'Clipboard blocked. Select and copy the text manually.' : 'Clipboard bị chặn. Hãy chọn và sao chép văn bản thủ công.'}</p>}
      <label>{en ? 'Offline guide — select to copy manually' : 'Hướng dẫn ngoại tuyến — có thể chọn để sao chép thủ công'}
        <textarea ref={guideRef} readOnly value={guide} rows={12} spellCheck={false} />
      </label>
    </details>
    <h3>{en ? 'After reopening: compare the installation' : 'Sau khi mở lại: đối chiếu bản đang dùng'}</h3>
    <p>{en ? 'Optionally choose receipt.json from the trusted maintenance tool (maximum 64 KiB). The file stays in this browser. Matching fields do not prove the file is authentic, recent or that a release signature is valid.' :
      'Có thể chọn receipt.json từ công cụ bảo trì đã tin cậy (tối đa 64 KiB). Tệp chỉ được đọc trong trình duyệt này. Trường khớp không chứng minh tệp có nguồn tin cậy, còn mới hoặc chữ ký phát hành hợp lệ.'}</p>
    <label>{en ? 'Choose upgrade receipt' : 'Chọn biên nhận nâng cấp'}
      <input type="file" accept=".json,application/json" onChange={event => void readReceipt(event.target.files?.[0])} />
    </label>
    {error && <p role="alert">{en ? 'Receipt is too large or uses an unsupported format. Use the static guide and compare the Build ID manually.' :
      'Biên nhận quá lớn hoặc sai định dạng. Dùng hướng dẫn tĩnh và đối chiếu Build ID thủ công.'}</p>}
    {!receipt && <p>{en ? 'No receipt loaded. Compare version, full Build ID, profile and the copied workspace manually.' :
      'Chưa đọc biên nhận. Đối chiếu thủ công version, toàn bộ Build ID, profile và đúng kho sao chép.'}</p>}
    {receipt && comparison && <div className="upgrade-comparison" aria-live="polite">
      <p>{en ? 'Expected Build ID from file' : 'Build ID kỳ vọng trong tệp'}: <code>{receipt.build_id}</code></p>
      <ul>
        <li>Build ID: {label(comparison.build)}</li>
        <li>{en ? 'Installation profile' : 'Profile bộ cài'}: {label(comparison.profile)}</li>
        <li>{en ? 'Copied workspace location' : 'Vị trí kho sao chép'}: {label(comparison.workspace)}</li>
      </ul>
      <p>{en ? 'If any field differs or is unknown, stop and check the installation and copied workspace. To roll back, close this app and open the old app with the old workspace.' :
        'Nếu có mục khác hoặc chưa xác định, dừng và kiểm tra đúng bản cài, đúng kho sao chép. Muốn quay lui, đóng bản này rồi mở ứng dụng cũ với kho cũ.'}</p>
    </div>}
    <details><summary>{en ? 'If an upgrade cannot continue' : 'Khi chưa thể nâng cấp'}</summary>
      <ul>
        <li>{en ? 'Untrusted package (UPDATE_*): verify the source and key through a trusted channel.' : 'Gói chưa tin cậy (UPDATE_*): xác minh nguồn và khóa qua kênh tin cậy.'}</li>
        <li>{en ? 'Busy workspace or backup: wait, save drafts and stop the old launcher/workers.' : 'Kho hoặc sao lưu bận: chờ, lưu nháp rồi dừng launcher/worker cũ.'}</li>
        <li>{en ? 'Out of space or partial installation: keep all files; retry with new destinations after checking status.' : 'Hết đĩa hoặc cài dở: giữ nguyên tệp; kiểm tra status rồi dùng đích mới để thử lại.'}</li>
        <li>{en ? 'Wrong Build ID, profile or workspace: stop and reopen the correct app/workspace pair. A matching version number is not enough.' : 'Sai Build ID, profile hoặc kho: dừng rồi mở đúng cặp ứng dụng và kho. Chỉ khớp số phiên bản là chưa đủ.'}</li>
      </ul>
    </details>
  </section>;
}
