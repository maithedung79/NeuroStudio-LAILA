/** The account workspace has different backup, environment and training controls. */
export function accountGuide(en: boolean) {
  const topics = [
    {
      page: 'home',
      vi: [
        'Bắt đầu với Iris',
        'Ở Dự án của tôi, chọn mẫu Iris. Mở Dữ liệu để xem cách chia tập huấn luyện, kiểm định và kiểm tra. Vào Mô hình để thử thuật toán hoặc điều chỉnh tham số.',
      ],
      en: [
        'Start with Iris',
        'Open My projects and choose the Iris template. Review the training, validation and test splits in Data Lab. Try a different algorithm or change its parameters in Model Lab.',
      ],
    },
    {
      page: 'home',
      vi: [
        'Dùng dữ liệu của bạn',
        'Chọn Nhập CSV hoặc tải bộ ảnh, mỗi thư mục con ứng với một lớp. Dữ liệu được gửi tới máy chủ. Với bảng, kiểm tra cột nhãn và các cột đầu vào trước khi huấn luyện.',
      ],
      en: [
        'Use your own data',
        'Import a CSV or images grouped in one folder per class. Imported files are uploaded to the server. For a table, check the target and input columns before training.',
      ],
    },
    {
      page: 'monitor',
      vi: [
        'Huấn luyện và theo dõi',
        'Trong Huấn luyện, chọn các chỉ số cần theo dõi rồi bấm Bắt đầu huấn luyện. Bạn có thể đóng tab và quay lại nếu máy chủ vẫn đang chạy. Xem trạng thái hoặc hủy tác vụ trong Quản lý tác vụ.',
      ],
      en: [
        'Train and monitor',
        'In Training Lab, choose metrics and start training. You can close the tab and come back while the server stays online. Check status or cancel a job in Task manager.',
      ],
    },
    {
      page: 'home',
      vi: [
        'Đánh giá và tải mã Python',
        'Mở dự án và vào Đánh giá. Dùng tập kiểm định để chọn mô hình, sau đó đánh giá tập kiểm tra một lần. Trong Xuất dự án, chọn lần chạy đã hoàn tất rồi bấm Tải Python project.',
      ],
      en: [
        'Evaluate and download Python code',
        'Open your project in Evaluation Lab. Tune on validation data and evaluate the test set once you have chosen a model. In Export Lab, choose a completed run and download the Python project.',
      ],
    },
    {
      page: 'home',
      vi: [
        'Tìm lại dự án và khôi phục',
        'Tìm theo tên, có thể gõ không dấu. Dùng Nhân bản để thử phương án khác. Trong Lịch sử, chọn phiên bản để xem hoặc khôi phục thành bản mới. Nếu hai tab cùng sửa, hãy lưu bản nháp thành bản sao. Dự án đã xóa có thể khôi phục từ Thùng rác.',
      ],
      en: [
        'Find and restore projects',
        'Search by name or duplicate a project to try another approach. History lets you inspect or restore an earlier version as a new revision. Save a conflicting draft as a copy. Removed projects can be restored from Trash.',
      ],
    },
    {
      page: 'account',
      vi: [
        'Mang cấu hình sang máy khác',
        'Trong Tài khoản của tôi, tải ZIP để giữ cấu hình mới nhất của dự án đang dùng và tiến độ học. Nhập lại ZIP sẽ tạo các dự án mới và giữ các bài đã hoàn thành. Bạn cần tự chuyển bộ dữ liệu và chọn lại trong Dữ liệu. Để lưu mô hình đã huấn luyện, dùng Xuất dự án.',
      ],
      en: [
        'Move to another computer',
        'Download a ZIP in My account for the latest active project settings and lesson progress. Importing creates new projects and keeps completed lessons. Transfer and reconnect datasets yourself. Use Export Lab to save a trained model.',
      ],
    },
    {
      page: 'account',
      vi: [
        'Tài khoản và đăng xuất',
        'Chọn ảnh đại diện để sửa tên hoặc đăng xuất. Đổi mật khẩu sẽ đăng xuất trên mọi thiết bị. Khi đổi tài khoản, các tab cùng trình duyệt chuyển sang tài khoản mới. Chờ hiện Đã lưu trước khi chuyển.',
      ],
      en: [
        'Account and sign-out',
        'Select your initials to edit your name or sign out. Changing your password signs out all devices. Switching accounts updates the other tabs in the same browser. Wait for Saved before switching.',
      ],
    },
    {
      page: 'setup',
      vi: [
        'Khi chưa thể huấn luyện',
        'Kiểm tra các thư viện trong Môi trường và xác nhận bộ dữ liệu đã sẵn sàng. Người quản lý máy chủ phụ trách cài thêm thư viện. Mã Python tùy chỉnh chỉ dùng trong chế độ cục bộ.',
      ],
      en: [
        'When training is unavailable',
        'Check the installed libraries in Environment and confirm that your dataset is ready. Contact the server operator for additional engines. Custom Python code is available only in local mode.',
      ],
    },
  ];
  return topics.map((topic) => [...(en ? topic.en : topic.vi), topic.page]);
}
