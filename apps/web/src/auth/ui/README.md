# Giao diện tài khoản Neuro Studio

`AuthPanel` nhận `client`, `locale` (`vi` hoặc `en`) và callback tùy chọn `onAuthenticated(session)`. Các kiểu trong `contracts.ts` tương thích với [client chung](../client/types.ts). Form không tự gọi HTTP, lưu token hay khởi tạo phiên. Ứng dụng chủ nạp `style.css` và `theme.css`.

## Chạy độc lập

Từ thư mục gốc dùng Node 22.6 trở lên và các gói đã khóa của dự án.

```sh
npm ci --prefix apps/web --no-audit --no-fund
node --experimental-strip-types --test apps/web/src/auth/ui/auth.test.mjs
npm run build --prefix apps/web
```

Để xem demo, tạo hai tệp tạm dưới `apps/web/`. Không thay đổi `src/main.tsx` và không commit hai tệp này.

**`demo.html`**

```html
<!doctype html>
<html lang="vi">
  <head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <link rel="icon" href="/favicon.svg">
    <title>Neuro Studio</title>
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="/demo.tsx"></script>
  </body>
</html>
```

**`demo.tsx`**

```tsx
import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import './src/style.css';
import './src/theme.css';
import { AuthDemo } from './src/auth/ui/AuthDemo';

createRoot(document.getElementById('root')!).render(<StrictMode><AuthDemo /></StrictMode>);
```

Chạy `npm run dev --prefix apps/web` rồi mở `/demo.html` tại địa chỉ Vite in ra. Chỉ dùng dữ liệu giả, chẳng hạn tên `review.user`, email `demo@example.org` và mật khẩu thử `demo-1234`. Đổi tình huống sẽ tạo lại form. Khi xong, dừng Vite và xóa hai tệp tạm.

## Checklist kiểm thử

- [ ] Đăng nhập và đăng ký thành công. Mật khẩu được xóa khỏi form. Tên hiển thị trống được bỏ qua. JSON không chứa trường xác nhận mật khẩu hoặc tùy chọn lưu phiên.
- [ ] Thử tên có dấu chấm, tên dài 3 và 32 ký tự, email sai, mật khẩu chỉ có khoảng trắng, mật khẩu xác nhận khác nhau và tên hiển thị dài hơn 80 ký tự.
- [ ] Dùng Tab, Shift+Tab, ←, →, Home, End và Enter. Khi gửi trống, focus về trường lỗi có `aria-invalid` và `aria-describedby` trỏ đúng thông báo. Thử nhãn khi có hai panel.
- [ ] Chuyển tiếng Việt và tiếng Anh khi có lỗi. Thử sai thông tin, trùng tài khoản, mất mạng và lỗi máy chủ. Kiểm tra trạng thái chờ, lỗi và focus trên giao diện sáng, tối và tương phản cao ở máy tính và điện thoại.
- [ ] Chọn phản hồi chậm. Thử gửi hai lần và chuyển tab. Chỉ một yêu cầu được gửi. Đổi tab trong lúc chờ phản hồi sẽ hủy yêu cầu cũ và bỏ qua kết quả muộn. Khi đã nhận cookie, cả hai tab bị khóa trong lúc xác nhận /me.
- [ ] Với client thử có thể điều khiển, tháo panel trước khi yêu cầu kết thúc rồi trả kết quả cũ sau kết quả mới. Chỉ phiên của panel đang hiển thị được chuyển cho ứng dụng. Thử callback ném lỗi và thông báo dài 220 ký tự liền nhau trên màn hình hẹp.

Các kiểm tra này dùng client giả hoặc HTTP client có `fetch` giả lập. HTTP client thật nhận AbortSignal. Việc hủy fetch không hoàn tác dữ liệu đã lưu hoặc cookie đã nhận. Xem [kiểm thử tích hợp trình duyệt](../../../../../docs/TEAM_ISSUES.md) với phản hồi cũ mô phỏng và đăng ký thật.
