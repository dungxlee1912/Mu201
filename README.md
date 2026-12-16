# Theo dõi MU6014 + MU201 (Hà Nội → Thượng Hải → London)

Trang tĩnh trên GitHub Pages, dữ liệu lấy từ Aviationstack (gói miễn phí 100 lần gọi/tháng) và cộng dồn vào `data.json`. Lịch sử giữ toàn bộ, không xoá ngày cũ.

## Cách chạy
- `.github/workflows/update.yml` chạy 2 lần mỗi ngày, mỗi lần một chuyến: 15:30 UTC (22:30 giờ VN) lấy MU6014 sau khi hạ cánh Phố Đông, 07:30 UTC (14:30 giờ VN) lấy MU201 sau khi hạ cánh London. GitHub thường chạy trễ 1-2 tiếng. Bấm Run workflow để chạy tay (lấy cả hai chuyến).
- Tổng 2 lần gọi mỗi ngày, khoảng 62 lần/tháng.
- `fetch_mu201.py` đếm số lần gọi trong tháng (`quota` trong data.json): quá 60 thì thôi thử cách tra dự phòng (mã ICAO CES6014, CES201), tới 95 thì ngừng gọi đến tháng sau.
- Gộp dữ liệu mới vào cũ: ô API trả trống thì giữ giá trị cũ, trạng thái không lùi (đã hạ cánh thì không quay về theo lịch).
- Kết quả lần chạy ghi vào `run` trong data.json; có lỗi thì trang hiện dòng báo và workflow báo lỗi (GitHub gửi thư).

## Cài đặt lần đầu
1. Lấy key miễn phí tại aviationstack.com.
2. Repo > Settings > Secrets and variables > Actions > New repository secret: tên `AVIATIONSTACK_KEY`.
3. Repo > Settings > Pages > Deploy from a branch > main > / (root).

## Tham số trang
- `?embed=1`: bỏ đầu trang và liên kết ra ngoài, dùng khi nhúng vào popup của webapp Gia đình DC.
- `?theme=dark` hoặc `?theme=light`: ép giao diện tối hoặc sáng (mặc định theo máy, có nút đổi trên đầu trang).

## Giờ
Aviationstack ghi giờ địa phương của từng sân bay nhưng gắn đuôi +00:00; trang đọc phần ngày giờ như giờ địa phương (HAN UTC+7, PVG UTC+8, LGW giờ London) và tính thời gian bay theo múi giờ.
