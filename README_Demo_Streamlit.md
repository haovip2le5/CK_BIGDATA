# Giao diện demo H&M PySpark

Ứng dụng đọc output `hm_nb1`, gói `hm_nb2` do A5 xuất và mô hình cuối `hm_serving` của Train_Final. Nó không chạy lại notebook hoặc huấn luyện ALS. Nút suy luận ALS đọc factor V/T hoặc F đã lưu để tính top-12 cho khách có factor. Output `hm_lgbm_standalone` dùng để đối chiếu thực nghiệm, không làm nguồn dự đoán của app.

## Chạy trên máy

Mở PowerShell tại thư mục dự án rồi chạy:

```powershell
python -m pip install -r requirements.txt
python -m streamlit run streamlit_app.py
```

Môi trường đang chạy được bản cũ có thể dùng lại. `requirements.txt` chỉ cài thư viện cho app/offline; nếu muốn bật AI, cài thêm `python -m pip install -r requirements-ai.txt` rồi cấu hình key trong phần kết nối AI. Không cần API key để chạy phân tích, tra cứu hoặc gợi ý ALS.

Ứng dụng cần `hm_nb1/LATEST.json`, `hm_nb2/LATEST.json` và `hm_serving/LATEST.json` cùng các artifact mà manifest chỉ tới. Nếu đặt output ở thư mục khác, đặt biến môi trường `HM_PROJECT_ROOT` thành đường dẫn tới thư mục chứa cả ba thư mục trước khi chạy. Thanh bên hiển thị biến thể, ứng viên và run đang được đọc để tránh nhầm gói cũ với A5.

## Năm trang giao diện

1. **Phân tích giao dịch:** KPI, xu hướng ngày/tuần/tháng, phân bố kênh, nhóm hàng và sản phẩm bán chạy; mặc định tuần cuối của nguồn. Chọn ngày/kênh/nhóm rồi bấm **Áp dụng bộ lọc**. Các thống kê dùng toàn bộ dòng NB1 khớp phạm vi; khách được đếm distinct trên cả khoảng, không cộng distinct theo tuần. Quét Parquet theo batch và cache theo run/bộ lọc. Có thể chọn cả khoảng ngày của kho; lần đầu có thể lâu hơn.
2. **Gợi ý sản phẩm:** ALS Time30 theo cấu hình A5 là phương án chính; tạo top-12 bằng factor V/T hoặc factor F của Train_Final. Hybrid/Mua lại/Phổ biến là các phương án đối chiếu. Không cần train lại để đổi giao diện.
3. **Tra cứu khách hàng:** hồ sơ, lịch sử mua và ảnh sản phẩm thật (nếu có). Nhận mã đầy đủ hoặc từ 6 ký tự đầu, bộ lọc lịch sử và CSV theo phần đang xem. Có nút chuyển khách sang trang Gợi ý sản phẩm.
4. **Trợ lý hỏi đáp:** mặc định offline, hỗ trợ các dạng câu hỏi được lập trình sẵn; AI là tùy chọn khi bật và có API key. Ngày không hợp lệ hoặc kênh ngoài 1/2 phải báo lỗi, không tự bỏ điều kiện. Dự đoán chỉ chạy khi bấm nút.
5. **Báo cáo & kiểm chứng:** chất lượng dữ liệu, benchmark, NB1B và đánh giá A5; hiển thị cấu hình ALS/final thực tế từ manifest và tải bảng đánh giá.

Trong Phân tích giao dịch, bảng tra cứu chỉ là **xem trước tối đa 200/500/1.000 dòng**; tìm mã khách/sản phẩm chỉ thu hẹp bảng, không đổi KPI ở trên. Nút CSV tải đúng bảng đang xem, không xuất toàn bộ kho. ZIP tổng hợp chứa phạm vi lọc và các bảng tổng hợp trên toàn bộ dữ liệu khớp phạm vi. Không gọi số dòng là số đơn hàng; price giữ thang gốc, chưa xác định đơn vị tiền.

Giao diện dùng màu đỏ trầm, nền sáng, menu trái và thẻ sản phẩm gọn hơn. Ảnh demo thiết kế chỉ là tham khảo; app lấy số liệu thật từ output. Ảnh sản phẩm đọc từ `images/` hoặc `images.zip` ở **Thiết lập dữ liệu**, không dùng ảnh minh họa do AI tạo để thay dữ liệu thật.

Các chỉ số V/T là backtest tháng 9/2020 trên cohort đã công bố. Mốc F dự đoán cho 23–29/09/2020, chưa có nhãn để chấm điểm. ALS tính điểm cho khách có factor; khách thiếu factor được bổ sung sản phẩm phổ biến.
