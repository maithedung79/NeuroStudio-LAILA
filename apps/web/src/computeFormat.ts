export type ComputeUsage = {
  used_seconds: number;
  limit_seconds: number;
  window_seconds: number;
  remaining_seconds: number;
  reset_at: number | null;
};

export function formatComputeDuration(seconds: number, en: boolean): string {
  const s = Math.max(0, seconds);
  if (s < 60) {
    const val = s < 10 && s > 0 ? s.toFixed(1) : String(Math.round(s));
    return val + (en ? 's' : ' giây');
  }
  const totalMinutes = Math.floor(s / 60);
  const remSeconds = Math.round(s % 60);
  if (totalMinutes < 60) {
    return remSeconds && s < 600
      ? `${totalMinutes}${en ? 'm' : 'p'} ${remSeconds}${en ? 's' : 's'}`
      : `${Math.round(s / 60)} ${en ? 'min' : 'phút'}`;
  }
  const hours = Math.floor(totalMinutes / 60);
  const mins = totalMinutes % 60;
  return mins
    ? `${hours}${en ? 'h' : 'g'} ${mins}${en ? 'm' : 'p'}`
    : `${hours} ${en ? 'hr' : 'giờ'}`;
}

export function formatResetTime(resetAt: number | null | undefined, en: boolean): string {
  if (typeof resetAt !== 'number' || !Number.isFinite(resetAt)) return '';
  return new Date(resetAt * 1000).toLocaleString(en ? 'en-US' : 'vi-VN');
}

export function computeQuotaMessage(en: boolean, resetAt?: number | null, resource='CPU'): string {
  const when = formatResetTime(resetAt, en);
  if (en) {
    return (
      resource+' compute quota reached for this cycle' +
      (when ? ` (resets at ${when})` : '') +
      '. You can still view or save projects, free storage, and download existing results.'
    );
  }
  return (
    'Tài khoản đã hết hạn mức thời gian '+resource+' trong chu kỳ' +
    (when ? ` (hồi lúc ${when})` : '') +
    '. Bạn vẫn có thể xem, lưu dự án, dọn dữ liệu và tải kết quả cũ.'
  );
}
