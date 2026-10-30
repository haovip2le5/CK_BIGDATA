
"""Customer-first live inference UI for saved H&M ALS models."""
from pathlib import Path
from html import escape
import json, os
import pandas as pd
import streamlit as st
from hm_demo_data import load_project, read_json, model_context, predict_customer

st.set_page_config(page_title="H&M | Gợi ý cho khách hàng", page_icon="🛍️", layout="wide")
st.markdown("""<style>
.stApp {background:#f7f7f3;} .block-container {max-width:1260px;padding-top:2rem;}
h1,h2,h3 {letter-spacing:-.03em;} [data-testid="stMetric"] {background:white;padding:16px;border:1px solid #e8e8e2;border-radius:14px;}
.hero-tag {color:#b51e35;font-size:12px;font-weight:750;letter-spacing:.16em;margin-bottom:8px;}
.hero-sub {color:#68716a;font-size:17px;max-width:800px;line-height:1.6;margin-bottom:28px;}
.product-empty {height:160px;border-radius:10px;background:linear-gradient(135deg,#eeede7,#f7f5f0);display:flex;flex-direction:column;align-items:center;justify-content:center;color:#6b6f67;text-align:center;margin:8px 0 12px;}
.product-empty b {font-size:20px;padding:15px;} .product-empty small {font-size:11px;letter-spacing:.08em;}
.badge {font-size:11px;letter-spacing:.06em;background:#f0f0ea;border-radius:20px;padding:5px 9px;display:inline-block;}
.product-name {font-size:16px;font-weight:650;line-height:1.35;min-height:45px;margin:10px 0 4px;}
.product-meta {font-size:13px;color:#72796f;margin-bottom:9px;}
</style>""", unsafe_allow_html=True)

METHODS = {"als": "ALS · mô hình đã học", "recent_repeat_als_popularity": "Hybrid · mua lại + ALS",
           "recent_repeat_popularity": "Mua lại + phổ biến", "popularity": "Sản phẩm phổ biến"}
SOURCES = {"als": "ALS tính điểm", "recent_repeat": "Mua lại gần đây",
           "popularity": "Phổ biến", "popularity_fill": "Phổ biến bổ sung"}

@st.cache_data(show_spinner=False)
def catalog(root, nb1_run_id, nb2_run_id):
    runs = load_project(root)
    lookup = pd.read_parquet(runs.nb2_artifact("article_lookup"))
    demo = pd.DataFrame(read_json(runs.nb2_artifact("demo_json")))
    if lookup.article_id.duplicated().any():
        raise ValueError("Danh mục có mã sản phẩm trùng.")
    return lookup, sorted(demo.customer_id.unique().tolist())

def clean(value, default="Chưa có thông tin"):
    return default if value is None or pd.isna(value) else str(value)

def product_image(root, article):
    if not root:
        return None
    image_root = Path(root).expanduser()
    # Real dataset images only. No download and no invented product photos.
    for p in [image_root / article[:3] / (article + '.jpg'), image_root / (article + '.jpg')]:
        if p.is_file():
            return str(p)
    return None

with st.sidebar:
    st.markdown('### H&M · Recommendation lab')
    page = st.radio('Không gian làm việc', ['Gợi ý cho khách hàng', 'Báo cáo & kiểm chứng'])
    with st.expander('Thiết lập dữ liệu'):
        root_path = st.text_input('Thư mục chứa hm_nb1 và hm_nb2',
            value=os.environ.get('HM_PROJECT_ROOT', str(Path(__file__).resolve().parent)), key='project_root')
        images_path = st.text_input('Thư mục images của bộ H&M (tùy chọn)',
            value=os.environ.get('HM_IMAGES_ROOT', str(Path(root_path) / 'images')), key='image_root')
    st.caption('Chạy trên CPU. Gợi ý mới được tính từ các factor ALS đã lưu.')

try:
    runs = load_project(root_path)
    lookup, demo_customers = catalog(str(runs.root), runs.nb1['run_id'], runs.nb2['run_id'])
except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
    st.error(f'Chưa đọc được dữ liệu dự án: {exc}')
    st.info('Đặt các thư mục hm_nb1 và hm_nb2 cạnh file app. Mở Thiết lập dữ liệu bên trái nếu chúng ở vị trí khác.')
    st.stop()

if page == 'Báo cáo & kiểm chứng':
    from hm_dashboard import render_report
    render_report(runs)
    st.stop()

st.markdown('<div class="hero-tag">PERSONALIZED FASHION · PYSPARK ALS</div>', unsafe_allow_html=True)
st.title('Lần mua tiếp theo, khách có thể thích gì?')
st.markdown('<div class="hero-sub">Chọn một khách hàng, để mô hình xếp hạng sản phẩm từ lịch sử mua, rồi khám phá 12 gợi ý dành cho khách đó.</div>', unsafe_allow_html=True)

windows = ['F', 'T', 'V'] if runs.serving else ['T', 'V']
labels = {'T': 'Đối chiếu test · 16–22/09/2020', 'V': 'Đối chiếu validation · 09–15/09/2020'}
if runs.serving:
    labels['F'] = f"Sau dữ liệu · {runs.serving['prediction_start']} đến {runs.serving['prediction_end']}"
window = st.selectbox('Bạn muốn gợi ý cho giai đoạn nào?', windows, format_func=labels.get, key='predict_window')
ctx = model_context(runs, window)
if window == 'F':
    st.success(f"Mô hình cuối đã học đến {ctx['history_end']}. Đang gợi ý cho {ctx['cutoff']} đến {ctx['target_end']}.")
else:
    st.info(f"Mô hình hiện tại học đến {ctx['history_end']}; đang xem dự đoán cho tuần kế tiếp trong dữ liệu lịch sử. "
            'Để gợi ý sau ngày cuối bộ dữ liệu (22/09/2020), chạy notebook Train_Final đi kèm và thêm thư mục hm_serving.')
st.caption('Dữ liệu dừng ở năm 2020. Đổi ngày trên lịch không làm mô hình biết xu hướng hay giao dịch năm 2026.')

with st.container(border=True):
    st.subheader('01 · Chọn khách hàng')
    mode = st.radio('Cách chọn', ['Chọn khách mẫu', 'Nhập mã khách cụ thể'], horizontal=True, key='customer_mode')
    if mode == 'Chọn khách mẫu':
        customer = st.selectbox('Khách có sẵn để thử nhanh', demo_customers,
            format_func=lambda u: f'{demo_customers.index(u) + 1:02d} · {u[:18]}…', key='sample_customer')
        st.caption('Có thể nhập mã khách khác trong danh mục NB1 bằng lựa chọn bên trên.')
    else:
        customer = st.text_input('Customer ID đầy đủ', placeholder='Dán mã khách hàng từ customers.csv hoặc NB1', key='manual_customer').strip()
    left, right = st.columns([2, 1])
    with left:
        method = st.selectbox('Cách tạo gợi ý', list(METHODS), format_func=METHODS.get, key='predict_method')
    with right:
        exclude_seen = st.checkbox('Chỉ gợi ý sản phẩm chưa mua', value=False, key='exclude_seen')
        st.caption('Bỏ chọn để giữ hành vi mua lặp của bài toán gốc.')
    clicked = st.button('Tạo 12 gợi ý cho khách này', type='primary', disabled=not customer, key='predict')

request_key = (str(runs.root), ctx['run_id'], customer, window, method, exclude_seen)
if clicked:
    with st.spinner('Đang đọc lịch sử của khách và tính điểm sản phẩm…'):
        try:
            result = predict_customer(runs, lookup, customer, window, method, exclude_seen)
            st.session_state['prediction'] = (request_key, result)
        except (OSError, ValueError, KeyError) as exc:
            st.session_state.pop('prediction', None)
            st.error(str(exc))

saved = st.session_state.get('prediction')
if not saved or saved[0] != request_key:
    st.markdown('### 02 · Bộ gợi ý dành riêng cho khách')
    st.caption('Bấm Tạo 12 gợi ý để mô hình tính điểm. Kết quả sẽ hiển thị dạng thẻ sản phẩm tại đây.')
    st.stop()

result = saved[1]
recs, history = result['recommendations'], result['history']
if method in ['als', 'recent_repeat_als_popularity'] and not result['has_factor']:
    st.warning('Khách có trong danh mục nhưng chưa có factor ALS ở mốc này. Danh sách bên dưới dùng sản phẩm phổ biến bổ sung.')
c1, c2, c3 = st.columns(3)
c1.metric('Lượt mua trước mốc', f'{len(history):,}')
c2.metric('Sản phẩm từng mua', int(history.article_id.nunique()) if not history.empty else 0)
c3.metric('Sản phẩm gợi ý', len(recs))
st.caption('Khách: ' + result['customer_id'])

with st.expander('Xem lịch sử mua của khách', expanded=False):
    if history.empty:
        st.info('Khách chưa có giao dịch trước mốc này.')
    else:
        h = history.merge(lookup, on='article_id', how='left', validate='many_to_one')
        groups = h.groupby('product_group_name').size().sort_values(ascending=False).head(6)
        if not groups.empty:
            st.bar_chart(groups.rename('Lượt mua'))
        st.caption(f'Lịch sử đã lọc riêng khách này, chỉ trước {ctx["cutoff"]}. Bảng hiển thị tối đa 100 dòng gần nhất.')
        cols = [c for c in ['t_dat', 'article_id', 'prod_name', 'product_group_name', 'colour_group_name'] if c in h.columns]
        st.dataframe(h[cols].head(100), hide_index=True, width='stretch')

st.markdown('### 02 · Bộ gợi ý dành riêng cho khách')
st.caption(METHODS[method] + ' · Điểm dùng để xếp hạng, không phải xác suất mua.')
has_images = any(product_image(images_path, str(a)) for a in recs.article_id)
if not has_images:
    st.caption('Chưa gắn ảnh sản phẩm. Đặt đường dẫn tới thư mục images thật của bộ H&M trong Thiết lập dữ liệu để hiện ảnh.')
for start in range(0, len(recs), 4):
    columns = st.columns(4)
    for col, (_, row) in zip(columns, recs.iloc[start:start + 4].iterrows()):
        with col, st.container(border=True):
            st.markdown(f'<span class="badge">#{int(row["rank"]):02d} · {escape(SOURCES.get(row["source"], row["source"]))}</span>', unsafe_allow_html=True)
            image = product_image(images_path, str(row.article_id))
            if image:
                st.image(image, use_container_width=True)
            else:
                group = escape(clean(row.get('product_group_name'), 'Sản phẩm'))
                st.markdown(f'<div class="product-empty"><b>{group}</b><small>CHƯA CÓ ẢNH SẢN PHẨM</small></div>', unsafe_allow_html=True)
            st.markdown(f'<div class="product-name">{escape(clean(row.get("prod_name")))}</div>', unsafe_allow_html=True)
            st.markdown(f'<div class="product-meta">{escape(clean(row.get("colour_group_name")))} · {escape(str(row.article_id))}</div>', unsafe_allow_html=True)
            st.caption('Đã từng mua' if row.purchased_before else 'Chưa từng mua trước mốc')
            if pd.notna(row.als_score):
                st.caption(f'Điểm ALS: {row.als_score:.4f}')

st.download_button('Tải danh sách gợi ý CSV', recs.to_csv(index=False).encode('utf-8-sig'),
                   file_name=f'goi_y_{customer[:12]}_{window}.csv', mime='text/csv')
with st.expander('Xem bảng chi tiết'):
    st.dataframe(recs, hide_index=True, width='stretch')
