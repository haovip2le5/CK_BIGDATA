"""Tạo bài báo khoa học (DOCX) theo phong cách bài báo mẫu của môn NLP.

Bố cục: tiêu đề, tác giả, tóm tắt, từ khóa, 1. Giới thiệu, 2. Các nghiên cứu có liên quan,
3. Mô hình và phương pháp đề xuất, 4. Thực nghiệm, 5. Kết luận, Tài liệu tham khảo.

Nguyên tắc: mọi con số trong bảng và trong văn bản đều được tính lại từ các thư mục kết quả
(scripts/paper_numbers.py); sau khi dựng xong, script kiểm tra từng số bắt buộc có mặt trong văn bản
và dừng nếu có số không khớp dữ liệu.
"""

from __future__ import annotations

import argparse
import re
import sys
import tempfile
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_iuh_bigdata_report as B  # noqa: E402
import paper_figures as pf  # noqa: E402
from paper_numbers import facts  # noqa: E402

ROOT = B.ROOT
DEFAULT_OUTPUT = ROOT / "Bai_bao_HM_Quan_ly_Giao_dich_Spark.docx"
J, C, L = WD_ALIGN_PARAGRAPH.JUSTIFY, WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.LEFT
BODY = 12.0
CONTENT_CM = 16.0

vi, fi = pf.vi, pf.vi_int


def fmb(x: float) -> str:
    return f"{x:,.1f}".replace(",", "X").replace(".", ",").replace("X", ".") + " MB"


def sgn(x: float, d: int = 5) -> str:
    return ("+" if x >= 0 else "−") + vi(abs(x), d)


def ci(t: tuple, d: int = 5) -> str:
    return f"[{sgn(t[1], d)}; {sgn(t[2], d)}]"


# ---------------------------------------------------------------------------
class Paper:
    def __init__(self) -> None:
        self.doc = Document()
        self.nfig = 0
        self.ntab = 0
        sec = self.doc.sections[0]
        sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
        sec.top_margin = sec.bottom_margin = Cm(2.3)
        sec.left_margin = sec.right_margin = Cm(2.5)
        sec.header_distance = Cm(1.1)
        sec.footer_distance = Cm(1.0)
        normal = self.doc.styles["Normal"]
        normal.font.name = "Times New Roman"
        normal.font.size = Pt(BODY)
        hp = sec.header.paragraphs[0]
        B.set_para_spacing(hp, before=0, after=0, line=1.0, align=WD_ALIGN_PARAGRAPH.RIGHT)
        B.set_run_font(hp.add_run("Project cuối môn Giới thiệu về Dữ liệu lớn"), size=11, italic=True)
        fp = sec.footer.paragraphs[0]
        B.set_para_spacing(fp, before=0, after=0, line=1.0, align=C)
        B.append_field(fp, "PAGE", placeholder="1", font_size=11)

    def runs(self, p, text: str, size: float = BODY, italic: bool = False, bold: bool = False) -> None:
        for k, part in enumerate(re.split(r"\*\*", text)):
            if part:
                B.set_run_font(p.add_run(part), size=size, bold=bold or k % 2 == 1, italic=italic)

    def para(self, text: str, size: float = BODY, align=J, before: float = 0, after: float = 4,
             line: float = 1.1, italic: bool = False, bold: bool = False, keep_next: bool = False):
        p = self.doc.add_paragraph()
        B.set_para_spacing(p, before=before, after=after, line=line, align=align, keep_next=keep_next)
        self.runs(p, text, size, italic, bold)
        return p

    def h1(self, text: str) -> None:
        self.para(text, size=14, bold=True, align=L, before=12, after=5, keep_next=True)

    def h2(self, text: str) -> None:
        self.para(text, size=12, bold=True, align=L, before=7, after=3, keep_next=True)

    def h3(self, text: str) -> None:
        self.para(text, size=12, bold=True, italic=True, align=L, before=4, after=2, keep_next=True)

    def bullet(self, text: str, marker: str = "•") -> None:
        p = self.doc.add_paragraph()
        B.set_para_spacing(p, before=0, after=3, line=1.1, align=J)
        p.paragraph_format.left_indent = Cm(1.0)
        p.paragraph_format.first_line_indent = Cm(-0.5)
        p.paragraph_format.tab_stops.add_tab_stop(Cm(1.0))
        B.set_run_font(p.add_run(marker + "\t"), size=BODY)
        self.runs(p, text)

    def figure(self, path: Path, caption: str, width: float = 14.5) -> None:
        self.nfig += 1
        p = self.doc.add_paragraph()
        B.set_para_spacing(p, before=4, after=2, line=1.0, align=C, keep_next=True)
        p.add_run().add_picture(str(path), width=Cm(width))
        self.para(f"Hình {self.nfig}. {caption}", align=C, after=8, before=0, line=1.05)

    def table(self, caption: str, headers, rows, widths, aligns=None, bold_rows=None, size: float = 10.5) -> None:
        self.ntab += 1
        self.para(f"Bảng {self.ntab}. {caption}", align=C, before=6, after=3, keep_next=True, line=1.05)
        aligns = aligns or [L] + [C] * (len(headers) - 1)
        B.add_styled_table(self.doc, headers, rows, widths, aligns, bold_rows=bold_rows, font_size=size)
        self.para("", after=2, line=0.6)

    def equation(self, omaths, idx: int, label: int) -> None:
        B.CONTENT_W_TWIPS = int(CONTENT_CM * 567)
        B.add_omml_equation(self.doc, omaths[idx], str(label))
        for r in self.doc.paragraphs[-1].runs:
            r.font.size = Pt(BODY)

    def all_text(self) -> str:
        parts = [p.text for p in self.doc.paragraphs]
        for t in self.doc.tables:
            for row in t.rows:
                parts += [c.text for c in row.cells]
        return "\n".join(parts)


# ---------------------------------------------------------------------------
def build(output: Path) -> None:
    F = facts()
    nb1, nb1_dir, c_nb1 = B.load_ready("hm_nb1")
    nb1b, nb1b_dir, c_nb1b = B.load_ready("hm_nb1b")
    a5, a5_dir, c_a5 = B.load_ready("hm_nb2")
    lgbm, lgbm_dir, c_lgbm = B.load_ready("hm_lgbm_standalone")
    final, _, c_final = B.load_ready("hm_serving")
    total_checks = c_nb1 + c_nb1b + c_a5 + c_lgbm + c_final
    omaths = B.extract_source_omaths()

    # ---- giá trị dùng trong văn bản (tất cả từ dữ liệu)
    M = F["metrics"]
    mapT = lambda m: M[("T", m)][0]
    recT = lambda m: M[("T", m)][1]
    hyb, als, rep, pop = "nb2_cascade_hybrid", "nb2_als_time30", "recent_repeat_popularity", "popularity"
    l13, l37 = "lgbm_standalone_sources", "lgbm_standalone_full"
    ba, bl = F["boot_a5"], F["boot_lg"]
    kk = lambda l, r: ba[("T", l, r, "map_at_12")]
    b_als_pop = kk("als", "popularity")
    b_als_rep = kk("als", "recent_repeat_popularity")
    b_hyb_rep = kk("recent_repeat_als_popularity", "recent_repeat_popularity")
    b_als_hyb = kk("als", "recent_repeat_als_popularity")
    b_hyb_als = (-b_als_hyb[0], -b_als_hyb[2], -b_als_hyb[1])
    b_l37_rep = bl[("T", "lgbm_full_vs_recent_repeat", "map_at_12")]
    b_l37_hyb = bl[("T", "lgbm_full_vs_cascade_hybrid", "map_at_12")]
    sel = F["selected"]
    val = F["val"]
    sig = F["sig"]
    sg = sig["by_signal"]
    gain_als = 100 * (mapT(als) / F["T_b0_als"] - 1)
    lay = F["layout"]
    ing = {r["label"]: r for r in F["ingest"]}
    q = F["q"]
    mb = F["mb"]
    hit = F["hit"]
    cm = F["T_cohort_map"]
    fin = F["final"]
    n_versions = F["nb1b_versions"] + 1
    ev = F["eval_users"]
    sA, sB_ = F["speedup_A"]
    assert F["quarantined"] == 0 and F["rows"] == fin["rows"]
    sh, n_rec_users = pf.cascade_shares()

    with tempfile.TemporaryDirectory() as tmp:
        tp = Path(tmp)
        figs = B.generate_figures(tp / "figs", nb1_dir, nb1b_dir, a5_dir, lgbm_dir)
        extra = B.generate_extra_figures(tp / "figs_x", nb1_dir, nb1b_dir)
        f_over = pf.overview_diagram(tp / "f_over.png", F["rows"])
        dup_s = float(ing["day1_replay"]["seconds"])
        f_txn = pf.txn_diagram(tp / "f_txn.png", dup_s)
        f_time = pf.timeline_figure(tp / "f_time.png")
        f_casc = pf.cascade_figure(tp / "f_casc.png")
        f_tune = pf.tuning_figure(tp / "f_tune.png")
        cases = pf.case_data(["07a12cdfa7e6", "e1cb9ae08a5b", "0196eed0284a", "0050daf92485"])
        f_hit = pf.case_figure(tp / "f_hit.png", cases[:2], True)
        f_miss = pf.case_figure(tp / "f_miss.png", cases[2:], False)
        demo = B.DEMO_DIR / "tong_quan.png"

        # ---- các khẳng định về từng ca minh họa phải đúng với dữ liệu, nếu không thì dừng
        c1, c2, c3, c4 = cases
        assert c1["ap"]["recent_repeat_als_popularity"] == 1.0 and c1["recs"]["recent_repeat_als_popularity"][1][:2] == ["recent_repeat", "recent_repeat"]
        assert c2["prior_n"] == 2 and c2["ap"]["recent_repeat_popularity"] == 0.0 and c2["ap"]["als"] == 1.0 and c2["recs"]["als"][0][0] in c2["actual"]
        assert c3["prior_n"] == 0 and all(s in ("popularity_fill", "popularity") for s in c3["recs"]["recent_repeat_als_popularity"][1])
        assert c4["prior_n"] == 19 and c4["ap"]["recent_repeat_als_popularity"] == 0.0 and str(c4["last"].date()) == "2020-08-09"
        grp = c4["lookup"].product_group_name
        assert all(grp.loc[a] == "Swimwear" for a in c4["recs"]["als"][0][:2]), "Hai gợi ý đầu của khách thứ tư phải là đồ bơi"

        P = Paper()
        d = P.doc

        # ------------------------------------------------------------------ tiêu đề
        P.para("QUẢN LÝ GIAO DỊCH THƯƠNG MẠI ĐIỆN TỬ QUY MÔ LỚN VỚI APACHE SPARK VÀ GỢI Ý SẢN PHẨM BẰNG LỌC CỘNG TÁC CÓ TRỌNG SỐ SUY GIẢM THEO THỜI GIAN",
               size=15, bold=True, align=C, before=6, after=8, line=1.15)
        P.para("[HỌ TÊN TÁC GIẢ 1]¹, [HỌ TÊN TÁC GIẢ 2]¹, BÙI THANH HÙNG¹", size=12, align=C, after=2)
        P.para("¹Khoa Công nghệ thông tin, Đại học Công nghiệp Thành phố Hồ Chí Minh", size=12, italic=True, align=C, after=2)
        P.para("[email tác giả 1], [email tác giả 2], [email giảng viên hướng dẫn]", size=11.5, align=C, after=2)
        P.para("Corresponding email: [email tác giả liên hệ]", size=11.5, align=C, after=8)

        P.para("**Tóm tắt:** Quản lý và khai thác dữ liệu giao dịch thương mại điện tử ở quy mô hàng chục triệu bản ghi là một bài toán điển hình của Dữ liệu lớn, "
               "đòi hỏi hệ thống vừa bảo toàn tính toàn vẹn dữ liệu và truy vấn nhanh, vừa khai thác được lịch sử mua sắm để gợi ý sản phẩm cho từng khách hàng. "
               f"Nghiên cứu này sử dụng bộ dữ liệu H&M Personalized Fashion Recommendations [[HM_DATASET]] gồm {fi(F['rows'])} giao dịch của {fi(F['customers_catalog'])} khách hàng trên {fi(F['articles_catalog'])} sản phẩm "
               "(20/09/2018 – 22/09/2020). Chúng tôi xây dựng một hệ thống gồm năm quy trình thực nghiệm trên Apache Spark: kiểm định lược đồ có cách ly dòng lỗi, "
               "lưu trữ Parquet phân vùng theo tuần, nhật ký giao dịch phiên bản hóa theo điều khiển đồng thời lạc quan cho việc nạp lô hằng ngày, bố cục sắp xếp theo khách hàng để tra cứu lịch sử, "
               "và mô hình gợi ý ALS-WR với trọng số suy giảm bán rã 30 ngày, kết hợp chiến lược Lai phân tầng và đối chiếu với LightGBM. "
               f"Kết quả cho thấy Parquet phân vùng tuần giảm dung lượng từ {fmb(mb['csv'])} xuống {fmb(mb['parquet_week'])} và rút ngắn truy vấn một tuần từ {vi(q[('A','csv')])} giây xuống {vi(q[('A','parquet')])}–{vi(q[('A','parquet_week')])} giây; "
               f"bố cục sắp xếp theo khách hàng giảm thời gian tra cứu một khách từ {vi(lay[('lookup','parquet_week')][0])} giây xuống {vi(lay[('lookup','customer_sorted')][0])} giây; nạp một lô hằng ngày mất khoảng {vi(F['daily_median_s'], 0)} giây so với {vi(F['full_rewrite_s'], 1)} giây khi ghi lại toàn bộ bảng. "
               f"Trên tuần kiểm tra độc lập ({fi(ev['T'])} khách), chiến lược Lai phân tầng đạt MAP@12 = {vi(mapT(hyb), 5)} và Recall@12 = {vi(recT(hyb), 5)}, cao hơn mốc Mua lại + Phổ biến có ý nghĩa thống kê "
               f"(khoảng tin cậy bootstrap 95% của chênh lệch MAP@12 là {ci(b_hyb_rep)}) và ngang với LightGBM 37 đặc trưng ({vi(mapT(l37), 5)}). "
               f"Hệ thống chưa giải quyết được nhóm khách chưa có lịch sử mua (MAP@12 = {vi(cm['hybrid'][1], 5)}) và mới được đánh giá trên một tuần kiểm tra.",
               size=11.5, after=5, line=1.05)
        P.para("**Từ khóa:** Dữ liệu lớn, Apache Spark, Lưu trữ hướng cột Parquet, Điều khiển đồng thời lạc quan, Lọc cộng tác phản hồi ngầm (ALS), Hệ gợi ý, Thương mại điện tử.",
               size=11.5, after=6, line=1.05)

        # ------------------------------------------------------------------ 1. GIỚI THIỆU
        P.h1("1. GIỚI THIỆU")
        P.para("Các nền tảng thương mại điện tử ghi nhận mỗi lượt mua của khách hàng thành một bản ghi giao dịch, và quy mô dữ liệu có thể đạt hàng chục triệu bản ghi chỉ sau vài năm hoạt động. "
               "Dữ liệu này vừa là đối tượng cần được lưu trữ, kiểm soát chất lượng và truy vấn hiệu quả, vừa là nguồn tín hiệu để xây dựng các hệ gợi ý sản phẩm cá nhân hóa. "
               "Vì vậy, bài toán quản lý giao dịch quy mô lớn gắn kỹ thuật dữ liệu lớn (Data Engineering) với mô hình hóa học máy (Machine Learning) trong cùng một quy trình.")
        P.para("Việc xử lý dữ liệu ở quy mô này gặp ba nhóm vấn đề kỹ thuật. Thứ nhất, định dạng văn bản thuần (CSV) có dung lượng lớn, tốc độ đọc chậm và dễ làm mất chữ số 0 đứng đầu ở mã sản phẩm 10 ký tự, "
               "hoặc vi phạm toàn vẹn khóa ngoại. Thứ hai, việc nạp bổ sung dữ liệu hằng ngày trực tiếp vào kho tệp có thể gây trùng lặp bản ghi, để lộ dữ liệu ghi dở khi gặp sự cố hoặc ghi đè lẫn nhau giữa các tiến trình song song. "
               "Thứ ba, ở tầng gợi ý, ma trận khách hàng–sản phẩm rất thưa, hành vi mua phụ thuộc mạnh vào thời gian gần và xu hướng mùa vụ; nếu không cắt mốc thời gian đúng, mô hình có thể dùng thông tin của tương lai (rò rỉ dữ liệu).")
        P.para("Để giải quyết các vấn đề này, nghiên cứu thực hiện năm quy trình thực nghiệm nối tiếp trên Apache Spark [[SPARK]], [[SPARK_SQL]] và LightGBM [[LGBM]], và minh họa kết quả bằng một ứng dụng Streamlit. "
               "Hệ thống được thử nghiệm trên bộ dữ liệu giao dịch của H&M [[HM_DATASET]]. Các đóng góp chính của nghiên cứu gồm:")
        P.bullet("Chúng tôi xây dựng quy trình nạp và kiểm định dữ liệu giao dịch bằng lược đồ khai báo tường minh, tách riêng các dòng vi phạm vào vùng cách ly kèm lý do và giữ nguyên các dòng trùng hoàn toàn vì chúng phản ánh số lượng mua thực tế.")
        P.bullet("Chúng tôi triển khai nhật ký giao dịch phiên bản hóa trên hệ tệp cục bộ theo điều khiển đồng thời lạc quan [[OCC]], cho phép nạp lô hằng ngày có chặn lô trùng, phát hiện xung đột ghi, sửa lô sai và khôi phục phiên bản trước.")
        P.bullet("Chúng tôi so sánh bốn bố cục lưu trữ (CSV, Parquet, Parquet phân vùng theo tuần, Parquet sắp xếp theo khách hàng) bằng các phép đo lặp có xóa bộ nhớ đệm, và chỉ ra bố cục phù hợp cho từng loại truy vấn.")
        P.bullet("Chúng tôi xây dựng quy trình đánh giá gợi ý chống rò rỉ dữ liệu, gồm cắt mốc theo tuần, khóa cấu hình bằng mã băm SHA-256 trước khi chấm tập kiểm tra và kiểm định bootstrap ghép cặp; trên quy trình này, chúng tôi đánh giá chiến lược Lai phân tầng và mô hình đối chứng LightGBM.")
        P.para("Ngoài phần giới thiệu, các phần còn lại của bài báo gồm: Phần 2 trình bày các nghiên cứu có liên quan. Phần 3 trình bày mô hình tổng quát và các thành phần của hệ thống. "
               "Phần 4 trình bày thực nghiệm và so sánh kết quả. Phần 5 trình bày kết luận và hướng phát triển.", before=2)

        # ------------------------------------------------------------------ 2. LIÊN QUAN
        P.h1("2. CÁC NGHIÊN CỨU CÓ LIÊN QUAN")
        P.para("Về xử lý phân tán, MapReduce [[MAPREDUCE]] đưa ra mô hình hai pha map và reduce trên cụm máy phổ thông, tự động chia dữ liệu, điều phối tác vụ và chạy lại khi nút lỗi. "
               "Tuy nhiên, mỗi bước phải ghi kết quả trung gian ra đĩa phân tán nên độ trễ lớn với các truy vấn nối tiếp và các thuật toán lặp nhiều vòng. "
               "Apache Spark [[SPARK]] giữ dữ liệu trung gian trong bộ nhớ để tăng tốc xử lý lặp, và Spark SQL [[SPARK_SQL]] bổ sung giao diện DataFrame cùng bộ tối ưu Catalyst để đẩy bộ lọc và cắt cột thừa trong kế hoạch truy vấn.")
        P.para("Về lưu trữ, Zeng và cộng sự [[ZENG_2023]] đánh giá thực nghiệm các định dạng lưu trữ hướng cột hiện đại (như Apache Parquet và ORC) về hiệu quả nén Snappy và cấu trúc nhóm dòng, còn Dremel [[DREMEL]] đề xuất biểu diễn cột cho dữ liệu lồng nhau ở quy mô lớn. "
               "Lưu trữ theo cột nén tốt các giá trị cùng kiểu và chỉ đọc các cột được truy vấn, nên phù hợp với truy vấn phân tích; ngược lại, việc tra cứu một khóa đơn lẻ trong bảng phân vùng theo thời gian vẫn có thể phải duyệt qua nhiều tệp.")
        P.para("Về giao dịch trên kho tệp, Kung và Robinson [[OCC]] đề xuất điều khiển đồng thời lạc quan: các giao dịch thực hiện không khóa rồi kiểm tra xung đột khi xác nhận. "
               "Delta Lake [[DELTA_LAKE]] áp dụng ý tưởng này lên kho đối tượng bằng nhật ký giao dịch JSON đánh số tuần tự, ghi tệp dữ liệu trước rồi xác nhận phiên bản bằng thao tác nguyên tử; "
               "cách làm này cho phép đọc lại bảng ở các phiên bản trước nhưng phát sinh thêm chi phí quản lý danh sách tệp.")
        P.para("Về gợi ý, Hu và cộng sự [[HU_2008]] mô hình hóa phản hồi ngầm bằng biến ưa thích nhị phân kèm độ tin cậy tăng theo cường độ tương tác, và Zhou và cộng sự [[ZHOU_2008]] song song hóa thuật toán bình phương tối thiểu luân phiên có trọng số (ALS-WR); "
               "thuật toán này có sẵn trong Spark MLlib [[MLLIB]]. Ferrari Dacrema và cộng sự [[DACREMA_2019]] cho thấy nhiều phương pháp nơ-ron gần đây khó vượt các mốc đối chứng đơn giản được cấu hình tốt, "
               "vì vậy việc đối chiếu với các mốc như Phổ biến hoặc Mua lại gần đây là cần thiết. LightGBM [[LGBM]] là cây tăng cường độ dốc dùng phân nhóm biểu đồ, và Xian và cộng sự [[XIAN_2023]] áp dụng trực tiếp LightgbmRanker trên tập dữ liệu H&M để xếp hạng ứng viên theo đa đặc trưng.")
        P.para("Tổng hợp các công trình trên cho thấy các hệ thống hiện tại vẫn còn một số hạn chế khi áp dụng vào bài toán này:")
        P.bullet("**Tra cứu điểm trên Parquet phân vùng theo thời gian:** truy vấn một khách hàng vẫn phải đọc gần như toàn bộ các tệp nếu không sắp xếp lại bố cục vật lý.")
        P.bullet("**Nạp lô trực tiếp vào kho tệp:** thiếu cơ chế chặn lô trùng, cô lập khi sự cố và phát hiện xung đột ghi nếu không có nhật ký giao dịch.")
        P.bullet("**ALS tĩnh:** mô hình dùng toàn bộ lịch sử nên phản ứng chậm với hành vi gần đây, và không gợi ý được cho khách chưa có lịch sử.")
        P.bullet("**Đánh giá dễ rò rỉ thời gian:** thiếu quy trình cắt mốc, khóa cấu hình trước khi chấm tập kiểm tra và đối chiếu với mốc đơn giản làm kết quả khó diễn giải.")
        P.para("Nghiên cứu này kế thừa các ý tưởng trên và kết hợp chúng thành một quy trình thống nhất: lưu trữ cột có nhật ký giao dịch cho tầng dữ liệu, và ALS-WR với trọng số suy giảm theo thời gian, chiến lược Lai phân tầng cùng mô hình đối chiếu LightGBM cho tầng gợi ý, "
               "được đánh giá trên cùng một cohort với kiểm định bootstrap [[BOOTSTRAP]].", before=2)

        # ------------------------------------------------------------------ 3. MÔ HÌNH
        P.h1("3. MÔ HÌNH VÀ PHƯƠNG PHÁP ĐỀ XUẤT")
        P.h2("3.1. Mô hình tổng quát")
        P.para("Chúng tôi đề xuất hệ thống quản lý và khai thác giao dịch gồm hai giai đoạn nối tiếp như thể hiện trong Hình 1:")
        P.bullet("**Giai đoạn I – Quản lý dữ liệu giao dịch:** gồm quy trình quản lý dữ liệu (nạp, kiểm định, lưu trữ đa bố cục, truy vấn) và quy trình nạp tăng dần có nhật ký giao dịch.", "–")
        P.bullet("**Giai đoạn II – Mô hình hóa gợi ý và triển khai:** gồm quy trình mô hình ALS (tín hiệu suy giảm theo thời gian, ALS-WR, chiến lược Lai phân tầng), quy trình đối chứng LightGBM và bước huấn luyện lại mô hình cuối phục vụ ứng dụng Streamlit.", "–")
        P.figure(f_over, "Sơ đồ hệ thống quản lý và gợi ý giao dịch.", 15.5)

        P.h2("3.2. Quản lý giao dịch trên Apache Spark")
        P.h3("3.2.1. Nạp và kiểm định dữ liệu")
        P.para("Ba tệp nguồn (giao dịch, khách hàng, sản phẩm) được băm bằng SHA-256 để hình thành một mã phiên bản dữ liệu duy nhất, nhờ đó chạy lại trên cùng dữ liệu không tạo bản sao dư thừa. "
               "Tệp giao dịch được đọc bằng lược đồ khai báo tường minh, giữ mã sản phẩm dạng chuỗi 10 chữ số. Bước kiểm định gồm hai phần: kiểm tra số cột hợp lệ từng dòng (dừng ngay nếu gặp lỗi dấu ngoặc kép hoặc bản ghi nhiều dòng, để không mất dòng mà không được ghi nhận), "
               "và kiểm tra giá trị gồm định dạng ngày, kênh bán thuộc {1, 2}, giá không âm hữu hạn và ràng buộc khóa ngoại với danh mục khách hàng và sản phẩm. Mọi dòng vi phạm được định tuyến sang vùng cách ly kèm nguyên nhân. "
               f"Các dòng trùng hoàn toàn ({fi(F['dup_rows'])} dòng) được giữ nguyên vì dữ liệu không có mã hóa đơn riêng cho từng món, nên mỗi dòng trùng phản ánh một đơn vị sản phẩm đã mua.")
        P.h3("3.2.2. Lưu trữ đa bố cục")
        P.para("Dữ liệu đã kiểm định được lưu ở ba bố cục đối chứng: CSV, Parquet nén Snappy không phân vùng và Parquet nén Snappy phân vùng theo ngày thứ Hai đầu tuần theo công thức (1), "
               f"để bộ tối ưu truy vấn có thể bỏ qua các thư mục nằm ngoài khoảng thời gian lọc ({F['weeks']} phân vùng tuần). Bố cục thứ tư sắp xếp và gom nhóm theo mã khách hàng ({F['sorted_files']} nhóm) nhằm giảm lượng dữ liệu phải đọc khi tra cứu lịch sử một khách.")
        P.equation(omaths, 252, 1)
        P.h3("3.2.3. Nhật ký giao dịch và nạp tăng dần")
        P.para("Để cập nhật giao dịch hằng ngày trên kho tệp cục bộ, bảng dữ liệu được tổ chức bất biến kèm thư mục nhật ký _txn_log gồm các tệp JSON đánh số tuần tự (000000.json, 000001.json, …), mỗi tệp ghi danh sách tệp được thêm và tệp bị gỡ ở một phiên bản. "
               "Hình 2 mô tả chu trình nạp một lô theo đúng thứ tự thực hiện. Mỗi lô được băm nội dung thành mã lô độc lập với tên tệp, nên lô nạp trùng bị bỏ qua; sau đó lô được kiểm định, các dòng vi phạm chuyển sang vùng cách ly. "
               "Ở chế độ append, lô bị từ chối nếu ngày đã tồn tại; ở chế độ replace, lô phải trùng và bao trọn các ngày của lô bị thay, tệp cũ bị gỡ và tệp mới được thêm trong cùng một phiên bản. "
               "Phiên bản v + 1 được xác nhận bằng thao tác tạo liên kết cứng (hard link) nguyên tử: nếu hai tiến trình cùng tranh chấp, tiến trình đến sau nhận ngoại lệ xung đột, đọc lại ảnh chụp mới và thử lại. "
               "Nếu tiến trình gặp sự cố trước khi xác nhận, tệp mới chưa nằm trong nhật ký nên bảng vẫn nguyên vẹn.")
        P.figure(f_txn, "Chu trình nạp một lô và xác nhận phiên bản nguyên tử của nhật ký giao dịch.", 15.5)

        P.h2("3.3. Tín hiệu suy giảm theo thời gian và ALS-WR")
        P.para("Tại mỗi tuần mục tiêu, chỉ các giao dịch trước ngày đầu tuần được dùng để huấn luyện (Hình 3). Mỗi lượt mua e của khách u với sản phẩm i có tuổi giao dịch a_e (số ngày đến ngày tham chiếu) và được gán trọng số suy giảm mũ với chu kỳ bán rã h ngày, "
               "trong đó cấu hình dùng h = 30 ngày (gọi là Time30) như công thức (2):")
        P.equation(omaths, 266, 2)
        P.para("Cường độ tương tác r_ui là tổng các trọng số này. Theo khuôn khổ phản hồi ngầm [[HU_2008]], biến ưa thích nhị phân p_ui bằng 1 nếu r_ui > 0, và độ tin cậy là c_ui theo công thức (3), với α là hệ số tin cậy. "
               "Thuật toán ALS-WR [[ZHOU_2008]], [[MLLIB]] tìm hai ma trận nhân tố ẩn k chiều cho khách hàng (x_u) và sản phẩm (y_i) bằng cách cực tiểu hóa hàm mục tiêu có chính quy hóa λ ở công thức (4), "
               "và luân phiên giải nghiệm đóng cho từng nhóm nhân tố ở công thức (5):")
        P.equation(omaths, 268, 3)
        P.equation(omaths, 270, 4)
        P.equation(omaths, 272, 5)
        P.para(f"Tập khách được chấm (cohort) gồm các khách có mã băm SHA-256 rơi vào 20/1.000 nhóm với hạt giống 2026, tổng cộng {fi(F['cohort_users'])} khách. Cấu hình được sàng lọc trên ba tuần cuốn chiếu CV_2 (26/08–01/09/2020), CV_1 (02/09–08/09/2020) và V (09/09–15/09/2020), "
               "sau đó cấu hình thắng được khóa bằng mã băm SHA-256 trước khi chấm một lần duy nhất trên tuần kiểm tra T (16/09–22/09/2020). Tuần F (23/09–29/09/2020) nằm sau dữ liệu nguồn nên chỉ dùng để phục vụ, chưa có nhãn.")
        P.figure(f_time, "Các cửa sổ thời gian cuốn chiếu và quy tắc chống rò rỉ dữ liệu.", 15.5)

        P.h2("3.4. Chiến lược Lai phân tầng và mô hình đối chiếu LightGBM")
        P.para("Chiến lược Lai phân tầng (Cascade Hybrid) kết hợp ba tầng nguồn theo thứ tự ưu tiên cố định để tạo đủ K = 12 gợi ý không trùng lặp (Hình 4): (1) sản phẩm khách đã mua lại trong 4 tuần gần nhất, xếp theo ngày gần nhất và tần suất; "
               "(2) ứng viên từ tích vô hướng vector ẩn của ALS; và (3) danh sách Phổ biến của tuần liền trước, dùng làm dự phòng cho khách chưa có nhân tố ALS. "
               f"Phần biểu đồ của Hình 4 thống kê nguồn của từng vị trí trên {fi(n_rec_users)} danh sách gợi ý của tuần T: tầng Mua lại chiếm {vi(sh.loc[1, 'recent_repeat'], 1)}% ở vị trí 1 và giảm còn {vi(sh.loc[12, 'recent_repeat'], 1)}% ở vị trí 12, "
               f"trong khi ALS chiếm {vi(sh.loc[12, 'als'], 1)}% ở vị trí 12; phần Phổ biến chiếm {vi(sh.loc[1, 'popularity'], 1)}% ở vị trí 1.")
        P.figure(f_casc, "Chiến lược Lai phân tầng (trên) và tỷ trọng nguồn của từng vị trí gợi ý trên tuần T (dưới).", 15.5)
        P.para("Để đối chiếu độc lập, mô hình LightGBM Ranker (không dùng ALS) xếp hạng tập ứng viên tổng hợp từ bốn kênh: Mua lại 4 tuần (tối đa 20 sản phẩm), đồng xuất hiện (co-occurrence) 56 ngày theo độ tương đồng cosine có trọng số IDF (tối đa 60), "
               "Phổ biến theo nhóm hàng 7 ngày (tối đa 20) và Phổ biến toàn cục 7 ngày (50). Mô hình được huấn luyện với hàm mục tiêu LambdaRank trên hai tuần CV_2 và CV_1, dừng sớm trên tuần V, rồi huấn luyện lại trên CV_2, CV_1 và V trước khi chấm một lần trên tuần T; "
               "hai cấu hình gồm 13 đặc trưng nguồn và 37 đặc trưng đầy đủ (thêm 24 đặc trưng lịch sử, tần suất, ngữ cảnh).")

        P.h2("3.5. Huấn luyện lại mô hình cuối và ứng dụng minh họa")
        ap = fin["als_params"]
        P.para("Sau khi hoàn tất đối chiếu trên tập T, bước huấn luyện cuối kiểm tra mã băm SHA-256 của cấu hình đã khóa, rồi huấn luyện lại mô hình ALS Time30 "
               f"(rank {int(ap['rank'])}, λ = {vi(ap['regParam'], 1)}, α = {vi(ap['alpha'], 0)}, {int(ap['maxIter'])} vòng lặp) một lần trên toàn bộ {fi(fin['rows'])} giao dịch đến hết ngày 22/09/2020 để phục vụ tuần F. "
               "Ứng dụng Streamlit đọc bảng nhân tố qua PyArrow và tính điểm bằng phép nhân ma trận NumPy; ứng dụng gồm năm phân hệ: phân tích giao dịch, gợi ý sản phẩm Top-12 (mặc định theo chiến lược Lai phân tầng A5), tra cứu khách hàng, báo cáo và kiểm chứng số liệu, và trợ lý hỏi đáp tiếng Việt với 7 công cụ truy vấn cố định.")

        # ------------------------------------------------------------------ 4. THỰC NGHIỆM
        P.h1("4. THỰC NGHIỆM")
        P.h2("4.1 Tập dữ liệu")
        P.para(f"Tập dữ liệu là H&M Personalized Fashion Recommendations [[HM_DATASET]], gồm ba tệp CSV có tổng dung lượng trên 3,7 GB: giao dịch ({fi(F['rows'])} dòng trong {F['weeks']} tuần, từ 20/09/2018 đến 22/09/2020), khách hàng ({fi(F['customers_catalog'])} khách) và sản phẩm ({fi(F['articles_catalog'])} mã). "
               f"Sau kiểm định, không có dòng nào bị cách ly; có {fi(F['customers_tx'])} khách và {fi(F['articles_tx'])} sản phẩm phát sinh giao dịch, trong đó kênh cửa hàng chiếm {vi(F['ch1_pct'], 1)}% và kênh trực tuyến chiếm {vi(F['ch2_pct'], 1)}%. "
               f"Hình 5 cho thấy phần lớn khách mua từ 6 đến 20 lượt ({fi(F['q7']['6-20'])} khách) và số khách được chấm ở mỗi cửa sổ thời gian. Dữ liệu được giữ nguyên, không lọc nhiễu hay loại dòng trùng, để phép đo thực hiện trên dữ liệu gốc.")
        P.figure(figs["1.2"], "Phân bố khách hàng theo số lượt mua và số khách được chấm theo cửa sổ thời gian.", 15.5)
        P.para("Các thực nghiệm lưu trữ, nạp tăng dần, mô hình ALS, LightGBM và huấn luyện lại mô hình cuối chạy trên Kaggle với Apache Spark 4.0.4 ở chế độ đơn máy local[4], bộ nhớ driver 8–12 GB; "
               "quy trình nạp tăng dần chạy trên Windows với Spark 4.2.0. Các lần chạy dùng hạt giống 2026.")

        P.h2("4.2 Phương pháp và kết quả đánh giá")
        P.h3("4.2.1 Phương pháp đánh giá")
        P.para("Với hạ tầng dữ liệu, chúng tôi đo dung lượng, và thời gian trung vị của ba truy vấn A (một tuần), B (toàn bảng) và C (có nối bảng sản phẩm) qua ba lượt đo xoay vòng thứ tự có xóa bộ nhớ đệm Spark; thời gian tra cứu lịch sử một khách được đo trên 60 lượt; "
               "với nạp tăng dần, chúng tôi đo thời gian từng lô và đối chiếu số dòng cùng dấu vân tay nội dung với kho gốc.")
        P.para("Với gợi ý, mỗi khách trong cohort có ít nhất một lượt mua trong tuần đánh giá được chấm bằng độ chính xác trung bình AP@K (công thức 6), trung bình trên các khách MAP@K (công thức 7) và độ bao phủ Recall@K (công thức 8) tại K = 12. "
               "Khác biệt giữa hai phương pháp được kiểm định bằng bootstrap ghép cặp theo khách, lấy mẫu lại 300 lần với mức tin cậy 95% [[BOOTSTRAP]].")
        P.equation(omaths, 309, 6)
        P.equation(omaths, 311, 7)
        P.equation(omaths, 313, 8)
        P.para(f"Trong đó, U là tập khách được chấm ({fi(ev['V'])} khách ở tuần V và {fi(ev['T'])} khách ở tuần T); R_u là tập sản phẩm khách u thực mua trong tuần đánh giá; rel_u(k) bằng 1 nếu sản phẩm hạng k thuộc R_u và P_u(k) là tỷ lệ trúng trong k vị trí đầu.")

        P.h3("4.2.2 Kết quả quản lý dữ liệu")
        P.para(f"Bảng 1 và Hình 6 cho thấy định dạng Parquet nén Snappy giảm dung lượng từ {fmb(mb['csv'])} (CSV) xuống {fmb(mb['parquet_week'])} ở bản phân vùng tuần ({vi(F['ratio_week'])} lần) và giảm thời gian truy vấn một tuần từ {vi(q[('A','csv')])} giây xuống {vi(q[('A','parquet')])}–{vi(q[('A','parquet_week')])} giây "
               f"(nhanh hơn khoảng {vi(sA, 0)}–{vi(sB_, 0)} lần). "
               f"Ở truy vấn A, bản phân vùng tuần ({vi(q[('A','parquet_week')])} giây) chậm hơn bản không phân vùng ({vi(q[('A','parquet')])} giây); nguyên nhân có thể là chi phí liệt kê {F['weeks']} thư mục phân vùng trên hệ tệp cục bộ lớn hơn lợi ích cắt tỉa, trong khi bản không phân vùng chỉ gồm {F['files']['parquet']} tệp (chưa được kiểm chứng riêng).")
        P.table("Dung lượng và thời gian truy vấn trung vị trên Kaggle.",
                ["Bố cục lưu trữ", "Dung lượng", "Số tệp", "Truy vấn A", "Truy vấn B", "Truy vấn C"],
                [[name, fmb(mb[fmt]), str(F["files"][fmt])] + [vi(q[(qq, fmt)]) + " s" for qq in "ABC"]
                 for name, fmt in (("CSV", "csv"), ("Parquet không phân vùng", "parquet"), ("Parquet phân vùng tuần", "parquet_week"))],
                [4.6, 2.4, 1.6, 2.4, 2.5, 2.5], bold_rows={2})
        P.figure(figs["1.3"], "Hiệu năng truy vấn theo bố cục lưu trữ và độ trễ tra cứu một khách hàng.", 15.5)
        lk_w, lk_s = lay[("lookup", "parquet_week")], lay[("lookup", "customer_sorted")]
        P.para(f"Với tra cứu lịch sử một khách (60 lượt đo, chạy trên Windows), bố cục sắp xếp theo khách hàng giảm lượng dữ liệu phải đọc từ {vi(lk_w[1] / 1e6, 1)} triệu dòng ({vi(lk_w[0])} giây) xuống {fi(lk_s[1])} dòng ({vi(lk_s[0])} giây), nhanh hơn khoảng {vi(lk_w[0] / lk_s[0], 0)} lần, đồng thời dung lượng chỉ còn {fmb(F['sorted_mb'])}. "
               f"Cần lưu ý rằng bố cục này không nhanh hơn ở các truy vấn quét theo thời gian hoặc toàn bảng: trên cùng máy, truy vấn A là {vi(lay[('A','parquet')][0])} giây (Parquet), {vi(lay[('A','parquet_week')][0])} giây (phân vùng tuần) và {vi(lay[('A','customer_sorted')][0])} giây (sắp xếp theo khách); "
               f"truy vấn B là {vi(lay[('B','parquet')][0])}; {vi(lay[('B','parquet_week')][0])} và {vi(lay[('B','customer_sorted')][0])} giây. Vì vậy mỗi bố cục phù hợp với một loại truy vấn riêng.")
        P.para(f"Bảng 2 trình bày chín kịch bản kiểm thử nạp tăng dần qua {n_versions} phiên bản ({c_nb1b}/{c_nb1b} kiểm tra đạt). Nạp một lô hằng ngày (khoảng {fi(ing['day7']['rows_written'])} dòng) mất trung vị {vi(F['daily_median_s'])} giây, so với {vi(F['full_rewrite_s'])} giây khi ghi lại toàn bộ bảng (Hình 7). "
               f"Nhật ký giao dịch phát hiện lô trùng nội dung sau {vi(dup_s)} giây, giữ nguyên bảng khi tiến trình gặp sự cố trước khi xác nhận, chặn được xung đột giữa hai tiến trình ghi đồng thời, cách ly đúng {int(ing['correction_replace']['quarantined_rows'])} dòng sai trong lô sửa ngày 22/09 và khôi phục bản gốc khớp dấu vân tay nội dung với kho ban đầu.")
        scen = [("day1", "Lô ngày 16/09 (khởi đầu)", "xác nhận (append)"), ("day1_replay", "Nạp lại lô ngày 16/09", "bỏ qua do trùng mã lô"),
                ("day3_crash", "Lô ngày 18/09, giả lập sự cố", "thất bại, bảng nguyên vẹn"), ("day3_retry", "Chạy lại lô ngày 18/09", "xác nhận (append)"),
                ("day6_writerB_stale", "Tiến trình B ghi trên phiên bản cũ", "phát hiện xung đột"), ("day6_writerB_retry", "Tiến trình B đọc lại và thử lại", "xác nhận (append)"),
                ("correction_without_replace", "Lô sửa ngày 22/09 dùng append", "từ chối do ngày đã tồn tại"), ("correction_replace", "Lô sửa ngày 22/09 dùng replace", f"xác nhận; cách ly {int(ing['correction_replace']['quarantined_rows'])} dòng lỗi"),
                ("restore_original_day", "Khôi phục bản gốc ngày 22/09", "xác nhận (replace), khớp kho gốc")]
        P.table("Các kịch bản kiểm thử nạp tăng dần với nhật ký giao dịch.",
                ["Kịch bản", "Hành động xử lý", "Phiên bản", "Dòng ghi", "Thời gian"],
                [[nm, act, f"{int(ing[lb]['version_before'])} → {int(ing[lb]['version_after'])}", fi(ing[lb]["rows_written"]), vi(ing[lb]["seconds"]) + " s"] for lb, nm, act in scen],
                [4.9, 4.6, 2.0, 2.0, 2.0], [L, L, C, C, C], size=10)
        P.figure(extra["incr"], "Thời gian nạp lô tăng dần so với ghi lại toàn bộ bảng.", 14.0)

        P.h3("4.2.3 Kết quả gợi ý")
        v0, vs_, v3, v1 = val["B0"], val[sel], val["T3_a40_reg0p4"], val["T1_iter12"]
        assert vs_[4] == max(v[4] for v in val.values()) and vs_[5] == max(v[5] for v in val.values())
        P.para(f"Ở bước khảo sát tín hiệu tương tác trên cấu hình nền (rank {int(v0[0])}, λ = {vi(v0[1], 1)}, α = {vi(v0[2], 0)}, {int(v0[3])} vòng lặp; lần chạy {sig['run_id']}, {sig['checks_passed']}/{sig['checks_total']} kiểm tra đạt), "
               f"trọng số suy giảm mũ với chu kỳ bán rã 30 ngày (Time30) đạt MAP@12 trung bình ba tuần CV_2, CV_1 và V là {vi(sg['time30']['mean_map'], 5)} (Recall@12 {vi(sg['time30']['mean_recall'], 5)}), "
               f"tăng {vi(sig['time30_gain_pct'], 1)}% so với đếm thô ({vi(sg['raw']['mean_map'], 5)}) và cao hơn log(1 + n) ({vi(sg['log']['mean_map'], 5)}), Time90 ({vi(sg['time90']['mean_map'], 5)}) và Time180 ({vi(sg['time180']['mean_map'], 5)}), "
               "nên được giữ làm tín hiệu đầu vào cho bước tinh chỉnh tiếp theo (Hình 8, trái). "
               f"Trên ba tuần kiểm định CV_2, CV_1 và V (Hình 8, phải), cấu hình ban đầu (rank {int(v0[0])}, λ = {vi(v0[1], 1)}) đạt MAP@12 trung bình {vi(v0[4], 5)} ở nhánh ALS đơn lẻ và {vi(v0[5], 5)} ở nhánh Lai phân tầng; "
               f"cấu hình được chọn (rank {int(vs_[0])}, λ = {vi(vs_[1], 1)}) đạt {vi(vs_[4], 5)} và {vi(vs_[5], 5)}, cao nhất ở cả hai nhánh. Hai cấu hình còn lại cho kết quả thấp hơn ({vi(v3[4], 5)} và {vi(v1[4], 5)} ở nhánh ALS; {vi(v3[5], 5)} và {vi(v1[5], 5)} ở nhánh Lai). "
               f"Trên tuần T, cấu hình được chọn nâng MAP@12 của ALS đơn lẻ từ {vi(F['T_b0_als'], 5)} lên {vi(mapT(als), 5)} (tăng {vi(gain_als, 1)}%) và của Lai phân tầng từ {vi(F['T_b0_hybrid'], 5)} lên {vi(mapT(hyb), 5)}.")
        P.figure(f_tune, "Khảo sát năm tín hiệu tương tác trên cấu hình nền (trái) và sàng lọc cấu hình ALS trên ba tuần kiểm định CV_2, CV_1, V (phải).", 15.5)
        P.para("Bảng 3 và Hình 9 so sánh sáu phương pháp trên tuần V và tuần T; Bảng 4 trình bày kiểm định bootstrap trên tuần T.")
        names = [("Phổ biến", pop), ("Mua lại + Phổ biến", rep), ("ALS Time30", als), ("Lai phân tầng", hyb), ("LightGBM 13 đặc trưng", l13), ("LightGBM 37 đặc trưng", l37)]
        P.table("MAP@12 và Recall@12 của các phương pháp trên tuần V và tuần T.",
                ["Phương pháp", "MAP@12 (V)", "Recall@12 (V)", "MAP@12 (T)", "Recall@12 (T)"],
                [[nm, vi(M[("V", m)][0], 5), vi(M[("V", m)][1], 5), vi(M[("T", m)][0], 5), vi(M[("T", m)][1], 5)] for nm, m in names],
                [4.6, 2.9, 2.9, 2.9, 2.9], bold_rows={3})
        P.figure(figs["1.5"], "So sánh MAP@12 và Recall@12 của sáu phương pháp trên tuần kiểm tra T.", 15.5)

        def verdict(t, pos: str) -> str:
            return "chứa 0" if t[1] <= 0 <= t[2] else (pos if t[0] > 0 else "thấp hơn có ý nghĩa")

        P.table("Kiểm định chênh lệch MAP@12 trên tuần T bằng bootstrap ghép cặp 95% (300 mẫu).",
                ["Cặp đối chiếu", "Chênh lệch", "Khoảng tin cậy 95%", "Diễn giải"],
                [["ALS − Phổ biến", sgn(b_als_pop[0]), ci(b_als_pop), verdict(b_als_pop, "ALS cao hơn")],
                 ["ALS − Mua lại + Phổ biến", sgn(b_als_rep[0]), ci(b_als_rep), verdict(b_als_rep, "ALS cao hơn")],
                 ["Lai − ALS", sgn(b_hyb_als[0]), ci(b_hyb_als), verdict(b_hyb_als, "Lai cao hơn")],
                 ["Lai − Mua lại + Phổ biến", sgn(b_hyb_rep[0]), ci(b_hyb_rep), verdict(b_hyb_rep, "Lai cao hơn")],
                 ["LightGBM 37 − Lai", sgn(b_l37_hyb[0]), ci(b_l37_hyb), verdict(b_l37_hyb, "LightGBM cao hơn")],
                 ["LightGBM 37 − Mua lại + Phổ biến", sgn(b_l37_rep[0]), ci(b_l37_rep), verdict(b_l37_rep, "LightGBM cao hơn")]],
                [5.4, 2.4, 4.4, 3.8], [L, C, C, C], size=10)
        P.para("Kết quả cho thấy ALS Time30 vượt Phổ biến (khoảng tin cậy hoàn toàn dương) nhưng không vượt mốc Mua lại + Phổ biến (khoảng tin cậy chứa 0). Một giải thích khả dĩ là ALS dùng toàn bộ lịch sử trước tuần T và không ưu tiên các giao dịch của vài tuần gần nhất. "
               f"Chiến lược Lai phân tầng ưu tiên sản phẩm vừa tương tác trong 4 tuần gần nhất trước khi bổ sung gợi ý từ ALS, và đạt MAP@12 = {vi(mapT(hyb), 5)}, Recall@12 = {vi(recT(hyb), 5)}, cao hơn cả ALS đơn lẻ ({sgn(b_hyb_als[0])}) lẫn Mua lại + Phổ biến ({sgn(b_hyb_rep[0])}). "
               f"LightGBM tăng từ {vi(mapT(l13), 5)} (13 đặc trưng) lên {vi(mapT(l37), 5)} (37 đặc trưng) khi bổ sung các đặc trưng lịch sử, xu hướng, màu và nhóm hàng, chênh lệch giá, tuy chưa tách riêng đóng góp của từng nhóm đặc trưng; "
               "chênh lệch LightGBM 37 − Lai có khoảng tin cậy chứa 0 nên chưa đủ bằng chứng để kết luận hai phương pháp khác nhau trên tuần T. Các giải thích này là suy luận từ kết quả, chưa được kiểm chứng bằng thí nghiệm loại trừ riêng.")
        P.para(f"Hình 10 và Hình 11 phân tích thêm theo nhóm khách. Trên {fi(F['T_warm'])} khách có lịch sử ({vi(100 * F['T_warm'] / ev['T'], 1)}%), Lai phân tầng ({vi(cm['hybrid'][0], 5)}) và LightGBM 37 đặc trưng ({vi(cm['lgbm37'][0], 5)}) đạt MAP@12 cao gấp hơn {int(min(cm['hybrid'][0], cm['lgbm37'][0]) / cm['popularity'][0])} lần Phổ biến ({vi(cm['popularity'][0], 5)}); "
               f"trái lại trên {F['T_cold']} khách chưa có lịch sử (cold-start, {vi(100 * F['T_cold'] / ev['T'], 1)}%), Mua lại, ALS và Lai phân tầng đều về mức nền Phổ biến ({vi(cm['hybrid'][1], 5)}). "
               f"Tỷ lệ khách trúng ít nhất một gợi ý trong top-12 tăng từ {vi(hit['popularity'][1], 2)}% ({hit['popularity'][0]} khách, Phổ biến) lên {vi(hit['als'][1], 2)}% (ALS), {vi(hit['hybrid'][1], 2)}% (Lai phân tầng) và {vi(hit['lgbm37'][1], 2)}% ({hit['lgbm37'][0]} khách, LightGBM 37 đặc trưng).")
        P.figure(figs["1.6"], "MAP@12 của nhóm có lịch sử và nhóm cold-start trên tuần T.", 15.5)
        P.figure(figs["1.7"], "Tỷ lệ khách trúng gợi ý (trái) và 12 đặc trưng có độ quan trọng cao nhất của LightGBM 37 đặc trưng (phải).", 15.5)

        P.h3("4.2.4 Phân tích các trường hợp dự đoán")
        P.para("Hình 12 và Hình 13 đối soát bốn khách ở tuần T; toàn bộ nội dung của hình (gợi ý, nguồn gợi ý, sản phẩm thực mua và AP@12) được tính từ kết quả gợi ý đã lưu và dữ liệu giao dịch, các khung màu xanh đánh dấu sản phẩm trùng khớp. "
               f"Ở nhóm dự đoán trúng, khách thứ nhất có {c1['prior_n']} lượt mua trước tuần T và được khớp đủ {len(c1['actual'])}/{len(c1['actual'])} sản phẩm ở hạng 1 và 2 nhờ tầng Mua lại; "
               f"khách thứ hai chỉ có {c2['prior_n']} giao dịch (cùng ngày {c2['last']:%d/%m/%Y}), tầng Mua lại không gợi ý được (AP@12 = {vi(c2['ap']['recent_repeat_popularity'], 3)}) nhưng ALS Time30 gợi ý đúng sản phẩm mới ở hạng 1.")
        P.figure(f_hit, "Hai khách có gợi ý trúng trên tuần T (ảnh sản phẩm từ bộ dữ liệu H&M; khung xanh: trùng khớp).", 15.5)
        P.figure(f_miss, "Hai khách có gợi ý chưa trúng trên tuần T (ảnh sản phẩm từ bộ dữ liệu H&M).", 15.5)
        P.para("Các trường hợp chưa trúng và kết quả tổng hợp cho thấy một số hạn chế của hệ thống:")
        P.bullet(f"**Khách chưa có lịch sử:** hệ thống chỉ dựa vào danh sách Phổ biến chung nên không bắt được nhu cầu cá nhân ({F['T_cold']} khách, MAP@12 = {vi(cm['hybrid'][1], 5)}).")
        P.bullet(f"**Chuyển mùa:** khách thứ tư có {c4['prior_n']} lượt mua, lần mua cuối vào {c4['last']:%d/%m/%Y} (trước tuần T hơn 5 tuần); hai gợi ý đầu của ALS đều thuộc nhóm đồ bơi trong khi sản phẩm mua ở tuần T là một áo sơ mi, nên AP@12 bằng 0. Đây là một ca đơn lẻ, chưa đủ để kết luận về ảnh hưởng của trọng số bán rã.")
        P.bullet(f"**Sản phẩm mới:** do chưa có đặc trưng hình ảnh hoặc nội dung sản phẩm ở tầng ứng viên, hệ thống không thể gợi ý trước cho {vi(F['T_new_pct'], 2)}% ({F['T_new_pairs']}/{fi(F['T_pairs'])}) cặp khách–sản phẩm thuộc các mã hàng xuất hiện lần đầu trong tuần T.")
        P.bullet("**Phạm vi đánh giá:** chỉ một tuần kiểm tra với cohort nhỏ (khoảng 2% tập khách), bootstrap 300 lần và một hạt giống ngẫu nhiên duy nhất; khảo sát chu kỳ bán rã được thực hiện trên cấu hình nền trước bước tinh chỉnh cuối; các phép đo thời gian chạy ở chế độ đơn máy trên hai môi trường khác nhau, không đại diện cho khả năng mở rộng trên cụm nhiều nút.")

        P.h3("4.2.5 Huấn luyện lại mô hình cuối và ứng dụng minh họa")
        P.para(f"Bước huấn luyện cuối sử dụng đúng cấu hình đã khóa để học lại trên toàn bộ {fi(fin['rows'])} giao dịch (tạo {fi(fin['training_pairs'])} cặp tương tác cho {fi(fin['users'])} khách và {fi(fin['items'])} sản phẩm trong {vi(fin['fit_seconds'])} giây, đạt {c_final}/{c_final} kiểm tra), phục vụ tuần F (23–29/09/2020). "
               f"Tuần này chưa có nhãn nên không có điểm MAP hay Recall. Tính cả năm lần chạy chính thức, hệ thống có {total_checks}/{total_checks} kiểm tra tự động đạt: quản lý dữ liệu {c_nb1}, nạp tăng dần {c_nb1b}, mô hình ALS {c_a5}, đối chứng LightGBM {c_lgbm} và huấn luyện lại mô hình cuối {c_final} (cộng thêm {sig['checks_passed']}/{sig['checks_total']} kiểm tra đạt ở lần chạy khảo sát 5 tín hiệu {sig['run_id']}). "
               "Hình 14 là giao diện ứng dụng Streamlit.")
        if demo.exists():
            P.figure(demo, "Giao diện ứng dụng Streamlit: gợi ý 12 sản phẩm kèm ảnh (trên), phân tích giao dịch và trợ lý hỏi đáp (dưới).", 15.0)

        # ------------------------------------------------------------------ 5. KẾT LUẬN
        P.h1("5. KẾT LUẬN")
        P.para(f"Nghiên cứu này đã xây dựng và đánh giá một quy trình quản lý, cập nhật và khai thác dữ liệu giao dịch thương mại điện tử trên Apache Spark với {fi(F['rows'])} giao dịch của H&M. "
               f"Ở tầng dữ liệu, lưu trữ Parquet phân vùng theo tuần giảm dung lượng hơn {int(F['ratio_week'])} lần và rút ngắn truy vấn theo tuần từ {vi(q[('A','csv')])} giây xuống {vi(q[('A','parquet')])}–{vi(q[('A','parquet_week')])} giây; nhật ký giao dịch phiên bản hóa cho phép nạp lô hằng ngày mất khoảng {vi(F['daily_median_s'], 0)} giây, chặn lô trùng, phát hiện xung đột và khôi phục bản gốc; "
               f"bố cục sắp xếp theo khách hàng giảm tra cứu một khách xuống {vi(lk_s[0])} giây. Ở tầng gợi ý, cấu hình ALS được sàng lọc nâng MAP@12 của ALS trên tuần T thêm {vi(gain_als, 1)}% so với cấu hình ban đầu, và chiến lược Lai phân tầng cao hơn mốc Mua lại + Phổ biến có ý nghĩa thống kê, ngang với LightGBM 37 đặc trưng trên tuần kiểm tra T.")
        P.para("Hệ thống còn một số hạn chế. Các phép đo thời gian thực hiện ở chế độ đơn máy trên hai môi trường khác nhau nên chưa phản ánh khả năng mở rộng; nhật ký giao dịch dùng liên kết cứng cục bộ nên phụ thuộc vào hệ tệp của một máy chủ; "
               "mô hình gợi ý còn yếu với khách chưa có lịch sử và sản phẩm mới; đánh giá chỉ trên một tuần và một hạt giống.")
        P.para("Trong tương lai, chúng tôi dự kiến: (1) triển khai trên cụm Spark nhiều nút kết hợp Delta Lake; (2) đánh giá cuốn chiếu nhiều tuần, nhiều mùa và nhiều hạt giống; "
               "(3) kết hợp điểm nhân tố ẩn của ALS vào tầng xếp hạng LightGBM; (4) bổ sung đặc trưng ảnh và mô tả văn bản của sản phẩm để xử lý cold-start và sản phẩm mới; (5) dùng chỉ mục láng giềng gần đúng để phục vụ gợi ý thời gian thực ở quy mô hàng triệu người dùng.")

        # ------------------------------------------------------------------ kiểm tra số liệu
        text = P.all_text()
        must = {
            "số dòng": fi(F["rows"]), "khách": fi(F["customers_catalog"]), "sản phẩm": fi(F["articles_catalog"]),
            "CSV MB": fmb(mb["csv"]), "Parquet tuần MB": fmb(mb["parquet_week"]), "tỷ lệ nén": vi(F["ratio_week"]), "dòng trùng": fi(F["dup_rows"]),
            "truy vấn A csv": vi(q[("A", "csv")]), "tra cứu": vi(lk_w[0]), "tra cứu sắp xếp": vi(lk_s[0]),
            "nạp lô": vi(F["daily_median_s"]), "ghi lại": vi(F["full_rewrite_s"]),
            "sig raw": vi(sg["raw"]["mean_map"], 5), "sig log": vi(sg["log"]["mean_map"], 5), "sig t30": vi(sg["time30"]["mean_map"], 5),
            "sig t90": vi(sg["time90"]["mean_map"], 5), "sig t180": vi(sg["time180"]["mean_map"], 5), "sig gain": vi(sig["time30_gain_pct"], 1) + "%",
            "MAP Lai": vi(mapT(hyb), 5), "Recall Lai": vi(recT(hyb), 5), "MAP LGBM13": vi(mapT(l13), 5), "MAP LGBM37": vi(mapT(l37), 5),
            "warm pop": vi(cm["popularity"][0], 5), "CI Lai-Repeat": ci(b_hyb_rep), "cold": vi(cm["hybrid"][1], 5),
            "B0 T": vi(F["T_b0_als"], 5), "tăng ALS": vi(gain_als, 1) + "%", "hit pop": vi(hit["popularity"][1], 2) + "%", "hit als": vi(hit["als"][1], 2) + "%",
            "hit hyb": vi(hit["hybrid"][1], 2) + "%", "hit l37": vi(hit["lgbm37"][1], 2) + "%", "sản phẩm mới": vi(F["T_new_pct"], 2) + "%", "cặp": f"{F['T_new_pairs']}/{fi(F['T_pairs'])}",
            "cặp huấn luyện": fi(fin["training_pairs"]), "thời gian huấn luyện": vi(fin["fit_seconds"]) + " giây", "kiểm tra": f"{total_checks}/{total_checks}",
            "cohort": fi(F["cohort_users"]), "tăng tốc": f"{vi(sA, 0)}–{vi(sB_, 0)} lần",
        }
        missing = [k_ for k_, v_ in must.items() if v_ not in text]
        assert not missing, f"Số liệu không có trong văn bản: {missing}"
        assert "21–38" not in text and "⚫" not in text and "●" not in text

        # ------------------------------------------------------------------ tài liệu tham khảo
        refs = B.assign_sequential_citations(d)
        P.h1("TÀI LIỆU THAM KHẢO")
        for num, ref in refs:
            p = d.add_paragraph()
            B.set_para_spacing(p, before=0, after=2.5, line=1.05, align=J)
            p.paragraph_format.left_indent = Cm(0.9)
            p.paragraph_format.first_line_indent = Cm(-0.9)
            B.set_run_font(p.add_run(f"[{num}] {ref}"), size=11)

        output.parent.mkdir(parents=True, exist_ok=True)
        d.save(str(output))
        print(f"PAPER_SAVED: {output} (refs={len(refs)}, figures={P.nfig}, tables={P.ntab}, numbers_checked={len(must)})")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    build(args.output.resolve())


if __name__ == "__main__":
    main()
