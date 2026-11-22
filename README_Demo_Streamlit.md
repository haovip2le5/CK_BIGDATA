# Giao diện demo H&M PySpark

Ứng dụng đọc output `hm_nb1`, gói `hm_nb2` do A5 xuất và mô hình cuối `hm_serving` của Train_Final. Nó không chạy lại notebook hoặc huấn luyện ALS. Nút suy luận ALS đọc factor V/T hoặc F đã lưu để tính top-12 cho khách có factor. Output `hm_lgbm_standalone` dùng để đối chiếu thực nghiệm, không làm nguồn dự đoán của app.

## Chạy trên máy

Mở PowerShell tại thư mục dự án rồi chạy:

```powershell
python -m pip install -r requirements.txt
python -m streamlit run streamlit_app.py
```

Ứng dụng cần `hm_nb1/LATEST.json`, `hm_nb2/LATEST.json` và `hm_serving/LATEST.json` cùng các artifact mà manifest chỉ tới. Nếu đặt output ở thư mục khác, đặt biến môi trường `HM_PROJECT_ROOT` thành đường dẫn tới thư mục chứa cả ba thư mục trước khi chạy. Thanh bên hiển thị biến thể, ứng viên và run đang được đọc để tránh nhầm gói cũ với A5.

## Bốn trang giao diện

1. **Gợi ý cho khách hàng:** tạo top-12 bằng factor V/T của A5 hoặc factor F của Train_Final; nhận mã khách trong danh mục NB1.
2. **Tra cứu khách hàng:** hồ sơ, lịch sử mua và ảnh sản phẩm của khách được chọn.
3. **Trợ lý hỏi đáp:** truy vấn dữ liệu ở chế độ offline hoặc dùng API AI khi được cấu hình.
4. **Báo cáo & kiểm chứng:** chất lượng dữ liệu, benchmark, NB1B và kết quả đánh giá A5.

Các chỉ số V/T là backtest tháng 9/2020 trên cohort đã công bố. Mốc F dự đoán cho 23–29/09/2020, chưa có nhãn để chấm điểm. ALS tính điểm cho khách có factor; khách thiếu factor được bổ sung sản phẩm phổ biến.
