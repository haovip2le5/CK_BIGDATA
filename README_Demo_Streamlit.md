# Giao diện demo H&M PySpark

Ứng dụng đọc các output đã lưu trong `hm_nb1` và `hm_nb2`. Nó không chạy lại NB1/NB2, không huấn luyện ALS và không tải bảng giao dịch 31,8 triệu dòng. Nút suy luận ALS đọc factor của mô hình đã lưu để tính top-12 cho một khách demo.

## Chạy trên máy

Mở PowerShell tại thư mục dự án rồi chạy:

```powershell
python -m pip install -r requirements.txt
python -m streamlit run streamlit_app.py
```

Ứng dụng cần `hm_nb1/LATEST.json` và `hm_nb2/LATEST.json` cùng các artifact mà manifest của hai lần chạy chỉ tới. Nếu đặt output ở thư mục khác, đặt biến môi trường `HM_PROJECT_ROOT` thành đường dẫn tới thư mục chứa cả `hm_nb1` và `hm_nb2` trước khi chạy.

## Ba khu vực

1. **Quản lý & chất lượng:** quy mô, ngày, kênh, dữ liệu thiếu, kiểm chứng nạp lại và manifest.
2. **Tra cứu & hiệu năng:** lịch sử 20 khách demo, benchmark truy vấn, dung lượng và đường cong quy mô.
3. **Gợi ý & đánh giá:** so sánh MAP@12/Recall@12, top-12 theo khách/phương pháp/cửa sổ, warm/cold và suy luận lại từ mô hình ALS.

Gợi ý và chỉ số là backtest ở hai cửa sổ tháng 9/2020, trên cohort đã công bố. Không diễn giải chúng là dự đoán mua hàng trực tiếp ngày hiện tại. ALS chỉ suy luận trực tiếp cho khách đã có factor; output NB2 dùng fallback khi thiếu factor.
