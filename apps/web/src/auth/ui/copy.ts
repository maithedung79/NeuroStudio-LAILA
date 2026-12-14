import type { Locale } from './contracts';

const vi = {
  panel: 'Tài khoản Neuro Studio',
  tabs: 'Chọn đăng nhập hoặc đăng ký',
  login: {
    tab: 'Đăng nhập', title: 'Chào mừng bạn trở lại',
    subtitle: 'Dùng email hoặc tên đăng nhập để tiếp tục.',
    submit: 'Đăng nhập', pending: 'Đang đăng nhập…', success: 'Đăng nhập thành công.',
  },
  register: {
    tab: 'Đăng ký', title: 'Tạo tài khoản',
    subtitle: 'Nhập thông tin để bắt đầu sử dụng Neuro Studio.',
    submit: 'Tạo tài khoản', pending: 'Đang tạo tài khoản…', success: 'Đã tạo tài khoản.',
  },
  labels: {
    identifier: 'Email hoặc tên đăng nhập', username: 'Tên đăng nhập', email: 'Email',
    display_name: 'Tên hiển thị (không bắt buộc)', password: 'Mật khẩu',
    confirmPassword: 'Xác nhận mật khẩu',
  },
  placeholders: {
    identifier: 'Email hoặc tên đăng nhập', username: 'minh.nguyen',
    email: 'ban@example.com', display_name: 'Nguyễn Minh', password: 'Nhập mật khẩu',
    newPassword: '8–128 ký tự', confirmPassword: 'Nhập lại mật khẩu',
  },
  validation: {
    identifier: 'Nhập email hoặc tên đăng nhập.',
    username: 'Dùng 3–32 ký tự gồm chữ cái A–Z, a–z, chữ số, dấu chấm, gạch dưới hoặc gạch ngang.',
    email: 'Nhập địa chỉ email hợp lệ, tối đa 254 ký tự.',
    display_name: 'Tên hiển thị dài tối đa 80 ký tự.',
    password: 'Nhập mật khẩu.',
    newPassword: 'Mật khẩu phải có 8–128 ký tự và không được chỉ gồm khoảng trắng.',
    confirmPassword: 'Mật khẩu xác nhận không khớp.',
  },
  errors: {
    AUTH_RATE_LIMITED: 'Quá nhiều yêu cầu. Vui lòng thử lại sau một phút.',
    INVALID_CREDENTIALS: 'Email, tên đăng nhập hoặc mật khẩu không đúng.',
    USER_ALREADY_EXISTS: 'Tên đăng nhập hoặc email đã được sử dụng.',
    VALIDATION_ERROR: 'Kiểm tra lại thông tin đã nhập.',
    NETWORK_ERROR: 'Không thể kết nối. Hãy kiểm tra kết nối mạng rồi thử lại.',
    HTTP_ERROR: 'Dịch vụ xác thực đang gặp sự cố. Vui lòng thử lại sau.',
    INVALID_RESPONSE: 'Phản hồi của máy chủ không hợp lệ. Vui lòng thử lại.',
    AUTH_REQUIRED: 'Vui lòng đăng nhập lại.',
    TOKEN_INVALID: 'Phiên không hợp lệ. Vui lòng đăng nhập lại.',
    TOKEN_EXPIRED: 'Phiên đã hết hạn. Vui lòng đăng nhập lại.',
    FORBIDDEN: 'Bạn không có quyền thực hiện thao tác này.',
    CSRF_REJECTED: 'Phiên làm việc đã thay đổi. Tải lại trang rồi thử lại.',
    SESSION_REQUIRED: 'Hãy tải lại trang để khởi tạo phiên làm việc.',
    CSRF_UNAVAILABLE: 'Phiên làm việc chưa sẵn sàng. Vui lòng tải lại trang.',
    CSRF_REQUIRED: 'Vui lòng tải lại trang để khởi tạo phiên làm việc.',
  },
  fallback: 'Không thể hoàn tất yêu cầu. Vui lòng thử lại.',
  callbackError: 'Xác thực thành công nhưng ứng dụng chưa thể mở phiên. Vui lòng tải lại trang.',
  demo: {
    heading: 'Thử giao diện tài khoản', language: 'Ngôn ngữ', theme: 'Giao diện',
    light: 'Sáng', dark: 'Tối', contrast: 'Tương phản cao', scenario: 'Tình huống',
    success: 'Thành công', invalid: 'Sai thông tin đăng nhập', conflict: 'Tài khoản đã tồn tại',
    network: 'Lỗi mạng', server: 'Lỗi máy chủ', slow: 'Phản hồi chậm',
    hint: 'Dùng thông tin giả. Bản thử này không gửi dữ liệu đến máy chủ.',
  },
};

const en: typeof vi = {
  panel: 'Neuro Studio account',
  tabs: 'Sign in or create an account',
  login: {
    tab: 'Sign in', title: 'Welcome back',
    subtitle: 'Use your email or username to continue.',
    submit: 'Sign in', pending: 'Signing in…', success: 'Signed in successfully.',
  },
  register: {
    tab: 'Register', title: 'Create your account',
    subtitle: 'Enter your details to get started with Neuro Studio.',
    submit: 'Create account', pending: 'Creating account…', success: 'Account created.',
  },
  labels: {
    identifier: 'Email or username', username: 'Username', email: 'Email',
    display_name: 'Display name (optional)', password: 'Password', confirmPassword: 'Confirm password',
  },
  placeholders: {
    identifier: 'you@example.com or username', username: 'alex.smith',
    email: 'you@example.com', display_name: 'Alex Smith', password: 'Enter your password',
    newPassword: '8–128 characters', confirmPassword: 'Re-enter your password',
  },
  validation: {
    identifier: 'Enter your email or username.',
    username: 'Use 3–32 characters made up of letters A–Z, a–z, numbers, dots, underscores or hyphens.',
    email: 'Enter a valid email address of up to 254 characters.',
    display_name: 'Use up to 80 characters for your display name.',
    password: 'Enter your password.',
    newPassword: 'Use 8–128 characters, including at least one non-space character.',
    confirmPassword: 'Passwords do not match.',
  },
  errors: {
    AUTH_RATE_LIMITED: 'Too many requests. Please try again in a minute.',
    INVALID_CREDENTIALS: 'The email, username or password is incorrect.',
    USER_ALREADY_EXISTS: 'This username or email is already in use.',
    VALIDATION_ERROR: 'Please check the information you entered.',
    NETWORK_ERROR: 'Unable to connect. Check your network and try again.',
    HTTP_ERROR: 'The authentication service is unavailable. Please try again later.',
    INVALID_RESPONSE: 'The server returned an invalid response. Please try again.',
    AUTH_REQUIRED: 'Please sign in again.',
    TOKEN_INVALID: 'Invalid session. Please sign in again.',
    TOKEN_EXPIRED: 'Your session expired. Please sign in again.',
    FORBIDDEN: 'You do not have permission to do that.',
    CSRF_REJECTED: 'The session changed. Refresh the page and try again.',
    SESSION_REQUIRED: 'Refresh the page to start a session.',
    CSRF_UNAVAILABLE: 'The local session is not ready. Please reload the page.',
    CSRF_REQUIRED: 'Please reload the page to start a local session.',
  },
  fallback: 'Unable to complete the request. Please try again.',
  callbackError: 'Authentication succeeded, but the app could not open your session. Please reload the page.',
  demo: {
    heading: 'Try the account forms', language: 'Language', theme: 'Theme',
    light: 'Light', dark: 'Dark', contrast: 'High contrast', scenario: 'Scenario',
    success: 'Success', invalid: 'Invalid credentials', conflict: 'Account already exists',
    network: 'Network error', server: 'Server error', slow: 'Slow response',
    hint: 'Use sample data. This demo sends nothing to the server.',
  },
};

export const AUTH_COPY = { vi, en };

export function authErrorMessage(error: unknown, locale: Locale): string {
  const { errors, fallback } = AUTH_COPY[locale];
  if (!error || typeof error !== 'object') return fallback;
  if ('code' in error && typeof error.code === 'string' && Object.hasOwn(errors, error.code)) {
    return errors[error.code as keyof typeof errors];
  }
  if ('detail' in error && typeof error.detail === 'string' && error.detail.trim()) {
    return error.detail;
  }
  return error instanceof Error && error.message.trim() ? error.message : fallback;
}
