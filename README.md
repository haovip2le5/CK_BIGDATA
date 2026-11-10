# H&M: dự đoán cho một khách hàng cụ thể

Bản này chuyển màn hình chính sang chọn/nhập khách → Tạo 12 gợi ý → xem thẻ sản phẩm.
Nút dự đoán tính điểm mới từ factor ALS đã lưu. Không lấy lại danh sách của 20 khách demo để giả làm kết quả tính mới.
Bạn có thể nhập bất kỳ `customer_id` trong danh mục NB1. Nếu chưa có factor ở mốc đã chọn, giao diện ghi rõ việc dùng Popularity dự phòng.

## 1. Chạy ngay với mô hình NB2 đang có

Giải nén bộ code và đặt ba file `.py` cùng cấp với hai thư mục output:

- `streamlit_app.py`: giao diện chính, thẻ sản phẩm, chọn khách, nút dự đoán.
- `hm_demo_data.py`: kiểm tra output, đọc lịch sử khách và tính điểm từ factor.
- `hm_dashboard.py`: giữ trang báo cáo NB1/NB2 từ phiên bản bạn gửi.
- `hm_nb1/`: giữ đầy đủ `LATEST.json`, `ingestion/`, `runs/`.
- `hm_nb2/`: giữ đầy đủ `LATEST.json`, `runs/`, bao gồm thư mục `models`.
- `images/`: tùy chọn, ảnh sản phẩm thật từ bộ dữ liệu H&M.
- `hm_serving/`: tùy chọn, mô hình cuối sau bước 2 bên dưới.

Mở Terminal trong thư mục chứa `streamlit_app.py` và chạy trên Windows:

```powershell
py -m pip install -r requirements.txt
py -m streamlit run streamlit_app.py
```

Nếu bạn đang dùng môi trường ảo có Python riêng, thay `py` bằng `python` cho cả hai lệnh.
Giao diện đọc factor bằng NumPy/PyArrow, không cần khởi chạy Spark hoặc cài Java trên máy demo.
Không cần sửa notebook NB1/NB2 đã chạy. App có thể cần vài giây để đọc Parquet lần đầu;
thời gian phụ thuộc ổ đĩa và phạm vi dữ liệu. Trọng số sản phẩm được giữ trong bộ nhớ để dùng lại.

Mở “Thiết lập dữ liệu” ở thanh bên nếu output đang ở một vị trí khác.
Chọn “Nhập mã khách cụ thể”, dán đầy đủ `customer_id`, chọn ALS rồi bấm “Tạo 12 gợi ý cho khách này”.
Các khách mẫu chỉ là lối chọn nhanh, không giới hạn phạm vi suy luận.

## 2. Gợi ý sau ngày cuối bộ dữ liệu

Mô hình T của NB2 học đến **15/09/2020**, phục vụ cửa sổ test **16–22/09/2020**.
Đó là dự đoán tương lai so với mốc train, nhưng vẫn thuộc giai đoạn có dữ liệu để đối chiếu.

Để học đủ **31.788.324 dòng đến 22/09/2020** bằng tín hiệu ALS đã chọn trong NB2 mở rộng, dùng `Train_Final_HM_Sau_Danh_Gia.ipynb`:

1. Import notebook trên Kaggle.
2. Add Input đúng một output NB1 và **output NB2 mở rộng** đã chạy thành công. Không gắn NB2 cũ cho bước này.
3. Giữ CPU. Save Version → Save & Run All.
4. Chờ dòng cuối `FINAL MODEL: READY`.
5. Tải thư mục `hm_serving` trong Output. Trên máy chạy app, đặt nó cạnh `hm_nb1` và **đúng output NB2 mở rộng dưới tên `hm_nb2`**. Không ghép mô hình cuối mới với NB2 cũ.
6. Tải lại app; màn hình sẽ có lựa chọn “Sau dữ liệu”, mặc định dùng mô hình cuối.

Notebook đọc tham số ALS và tín hiệu tương tác đã khóa trên rolling validation của NB2 mở rộng. Với output hiện có, tín hiệu là `time_decay` half-life 30 ngày. Notebook tính tuổi giao dịch tại ngày cuối nguồn, fit một lần bằng toàn bộ accepted data,
lưu/nạp lại mô hình và kiểm tra. Nó không thay đổi NB2 và không ghi thêm điểm test cho mô hình cuối.
Ngày gợi ý được tính từ ngày cuối nguồn + 1, mặc định 7 ngày; với H&M này là **23–29/09/2020**.
Không có nhãn của tuần này để chấm MAP/Recall. Chưa chạy trên dữ liệu H&M thật trong môi trường phát triển;
kiểm thử tích hợp dùng dữ liệu tổng hợp tách riêng, không được đưa vào báo cáo thực nghiệm của nhóm.

Gợi ý là danh sách xếp hạng sở thích ước lượng. Mô hình không dự đoán chắc chắn khách mua món nào,
ngày mua, số lượng hoặc số tiền, và không tự biết xu hướng sau năm 2020.

## 3. Hiện ảnh sản phẩm

NB1/NB2 không xuất ảnh. Muốn có ảnh trong thẻ, giữ ảnh thật của bộ H&M trong thư mục `images`.
Hai dạng đường dẫn được hỗ trợ:

```text
images/010/0108775015.jpg
images/0108775015.jpg
```

Hoặc nhập đường dẫn thư mục ảnh ở Thiết lập dữ liệu. Ảnh chỉ dùng để hiển thị;
ALS hiện tại học từ mã khách, mã sản phẩm và số lượt mua. Không có ảnh thì thẻ hiện tên/nhóm/màu và thông báo chưa có ảnh.
App không tải hoặc tạo ảnh giả, không gán nhãn đoán cho ảnh thiếu.

## 4. Cách trình bày demo

1. Chọn một khách và mở lịch sử mua; bảng lấy giao dịch đúng khách trước mốc mô hình, không chỉ mẫu NB1.
2. Dùng ALS để cho thấy điểm được tính từ mô hình đã học và nhận 12 thẻ gợi ý.
3. Thử một mã khách khác ngoài danh sách mẫu; kết quả có thể khác tùy factor đã học.
4. Chuyển hybrid hoặc baseline để so sánh. Bật “Chỉ gợi ý sản phẩm chưa mua” nếu muốn khám phá hàng mới.
5. Tải CSV hoặc chuyển “Báo cáo & kiểm chứng” để xem kết quả đánh giá gốc.

Lọc sản phẩm đã mua là tùy chọn khi demo; các điểm MAP/Recall của NB2 vẫn thuộc quy tắc gốc cho phép mua lặp.
Điểm ALS không phải xác suất hoặc phần trăm chính xác. Không dùng danh sách demo để thay đổi lựa chọn chính đã khóa.
Các điểm rất gần nhau có thể đổi thứ tự do tính toán số thực hoặc xử lý hòa điểm giữa NumPy và Spark.

## 5. Kiểm tra đã thực hiện

- Tính mới cho khách ngoài tập demo và kiểm tra kết quả thay đổi theo vector khách.
- Lịch sử đúng cutoff, đủ 12 sản phẩm không trùng, lọc hàng đã mua, các nhánh ALS/hybrid/baseline.
- Khách không có factor dùng fallback và khách không có trong mapping bị từ chối rõ ràng.
- Chạy các thao tác chính bằng Streamlit AppTest; giữ trang báo cáo cũ.
- Notebook final được kiểm tra bằng một lần fit Spark nhỏ và nạp lại mô hình; không phải kết quả H&M thật.

Tài liệu cơ chế ALS: https://spark.apache.org/docs/4.0.4/ml-collaborative-filtering.html

## 6. Notebook bổ sung NB1B: nạp tăng dần và tối ưu truy vấn

`NB1B_HM_Quan_ly_Giao_dich_Bo_sung.ipynb` đọc output NB1 đã `ready` và ghi kết quả vào `hm_nb1b/`; không sửa NB1.

- Nạp tăng dần 7 ngày cuối (16–22/09/2020) thành 7 lô CSV qua bảng có nhật ký phiên bản `_txn_log`:
  bỏ qua nạp lặp/đổi tên file, phục hồi khi lỗi trước commit, phát hiện hai writer cùng ghi,
  từ chối lô trùng ngày, lô sửa bằng `mode='replace'`, đọc lại phiên bản cũ. Kết quả cuối trùng đa tập với NB1.
- `explain('formatted')`, thống kê footer Parquet và số dòng Spark thực đọc cho truy vấn A.
- Tra cứu lịch sử theo khách trên layout sắp xếp theo `customer_id`, kèm chi phí ghi và đổi lại ở truy vấn A/B.

Chạy trên máy: `py -m pip install pyspark` (cần Java 17+), mở notebook và Run All trong thư mục chứa `hm_nb1`.
Trên Kaggle: Add Input output NB1, CPU, Save & Run All. Thời gian chỉ so sánh trong cùng một lần chạy;
lần chạy kèm theo dùng Spark 4.2.0 trên Windows, khác môi trường Kaggle của NB1 (Spark 4.0.4).
