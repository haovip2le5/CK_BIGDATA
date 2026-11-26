"""Customer-first live inference UI for saved H&M ALS models."""
from pathlib import Path
import json, os
import pandas as pd
import streamlit as st
from hm_demo_data import load_project, read_json, model_context, predict_customer
from hm_ui import (default_image_source, hero, inject_css, kpis, product_cards, product_strip, product_thumbnail,
                   section, side_label, sidebar_brand)

st.set_page_config(page_title="Retail Transaction Lab · H&M", page_icon="🛍️", layout="wide")
inject_css()

METHODS = {"recent_repeat_als_popularity": "Lai phân tầng A5", "als": "ALS A5",
           "recent_repeat_popularity": "Mua lại + phổ biến", "popularity": "Phổ biến"}
SOURCES = {"als": "ALS tính điểm", "recent_repeat": "Mua lại gần đây",
           "popularity": "Phổ biến", "popularity_fill": "Phổ biến bổ sung"}
SOURCE_KIND = {"als": "als", "recent_repeat": "repeat"}
PAGES = ['Phân tích giao dịch', 'Gợi ý sản phẩm', 'Tra cứu khách hàng', 'Trợ lý hỏi đáp', 'Báo cáo & kiểm chứng']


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


def product_image(source, article):
    # Real dataset images only (images/ folder or the Kaggle images.zip). No invented product photos.
    return product_thumbnail(source, str(article))


with st.sidebar:
    sidebar_brand()
    side_label('Không gian làm việc')
    with st.container(key='nav'):
        if st.session_state.get('navigation_page') == 'Gợi ý cho khách hàng':
            st.session_state['navigation_page'] = 'Gợi ý sản phẩm'
        page = st.radio('Không gian làm việc', PAGES, label_visibility='collapsed', key='navigation_page')
    side_label('Dữ liệu')
    with st.expander('Thiết lập dữ liệu'):
        root_path = st.text_input('Thư mục dữ liệu dự án',
            value=os.environ.get('HM_PROJECT_ROOT', str(Path(__file__).resolve().parent)), key='project_root')
        st.caption('Thư mục này chứa hm_nb1, hm_nb2 và hm_serving của cùng lần đánh giá A5.')
        images_path = st.text_input('Ảnh sản phẩm: thư mục images hoặc file images.zip (tùy chọn)',
            value=os.environ.get('HM_IMAGES_ROOT', default_image_source(root_path)), key='image_root',
            help='Đọc thẳng từ images.zip của Kaggle, không cần giải nén.')

try:
    runs = load_project(root_path)
    lookup, demo_customers = catalog(str(runs.root), runs.nb1['run_id'], runs.nb2['run_id'])
except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
    st.error(f'Chưa đọc được dữ liệu dự án: {exc}')
    st.info('Đặt các thư mục hm_nb1 và hm_nb2 cạnh file app. Mở Thiết lập dữ liệu bên trái nếu chúng ở vị trí khác.')
    st.stop()

with st.sidebar:
    variant = runs.nb2.get('experiment_variant', 'NB2 gốc')
    candidate = runs.nb2.get('selected_candidate_id', 'không rõ')
    side_label('Trạng thái hệ thống')
    st.markdown('<div class="hm-ready"><span></span> Kho dữ liệu sẵn sàng</div>', unsafe_allow_html=True)
    st.caption('ALS Time30 · cấu hình A5' if str(variant).startswith('A5_') else 'PySpark ALS · mô hình đã lưu')
    st.caption('CPU · suy luận từ mô hình đã huấn luyện')
    with st.expander('Phiên bản dữ liệu và mô hình'):
        st.caption(f"NB1: {runs.nb1['run_id']}")
        st.caption(f"NB2: {runs.nb2['run_id']}")
        st.caption(f"Ứng viên: {candidate}")
        if runs.serving:
            st.caption(f"Final: {runs.serving['run_id']}")
        st.json(runs.nb2.get('selected_als_params', {}), expanded=False)
if runs.serving_warning:
    st.warning(runs.serving_warning)

if page == 'Phân tích giao dịch':
    from hm_analytics import render_analytics
    render_analytics(runs, lookup)
    st.stop()

if page == 'Tra cứu khách hàng':
    from hm_customer import render_customer
    render_customer(runs, lookup, demo_customers, images_path)
    st.stop()

if page == 'Trợ lý hỏi đáp':
    from hm_chat import render_chat
    render_chat(runs, lookup)
    st.stop()

if page == 'Báo cáo & kiểm chứng':
    from hm_dashboard import render_report
    render_report(runs)
    st.stop()

windows = ['F', 'T', 'V'] if runs.serving else ['T', 'V']
labels = {'T': 'Đối chiếu test · 16–22/09/2020', 'V': 'Đối chiếu validation · 09–15/09/2020'}
if runs.serving:
    labels['F'] = f"Sau dữ liệu · {runs.serving['prediction_start']} đến {runs.serving['prediction_end']}"
window = st.session_state.get('predict_window', windows[0])
window = window if window in windows else windows[0]
if st.session_state.get('predict_window') not in windows:
    st.session_state['predict_window'] = window
ctx = model_context(runs, window)

hero('Gợi ý cá nhân hoá · Lai phân tầng A5',
     'Gợi ý sản phẩm',
     'Chọn khách và giai đoạn để tạo Top-12 gợi ý chính theo chiến lược Lai phân tầng A5 (Mua lại 4 tuần → ALS Time30 → Phổ biến 1 tuần). '
     'Cấu hình ALS Time30 được khóa từ thí nghiệm A5 và huấn luyện lại ở bước final.',
     [('Mô hình học đến', str(ctx['history_end'])), ('Dự đoán cho', f"{ctx['cutoff']} → {ctx['target_end']}"),
      ('Mốc', 'Sau dữ liệu' if window == 'F' else 'Đối chiếu ' + window)])

section('01', 'Chọn giai đoạn và khách hàng')
with st.container(border=True):
    left, right = st.columns([1.15, 1])
    with left:
        st.selectbox('Giai đoạn dự đoán', windows, format_func=labels.get, key='predict_window')
        mode = st.radio('Cách chọn khách', ['Chọn khách mẫu', 'Nhập mã khách cụ thể'], horizontal=True,
                        key='customer_mode')
        if mode == 'Chọn khách mẫu':
            customer = st.selectbox('Khách có sẵn để thử nhanh', demo_customers,
                format_func=lambda u: f'Khách {demo_customers.index(u) + 1:02d} · {u[:18]}…', key='sample_customer')
        else:
            customer = st.text_input('Customer ID đầy đủ', placeholder='Dán mã khách hàng 64 ký tự từ customers.csv',
                                     key='manual_customer').strip()
    with right:
        method = st.selectbox('Cách tạo gợi ý', list(METHODS), format_func=METHODS.get, key='predict_method')
        exclude_seen = st.checkbox('Chỉ gợi ý sản phẩm chưa mua', value=False, key='exclude_seen')
        st.caption('Bỏ chọn để giữ hành vi mua lặp của bài toán gốc. Dữ liệu dừng ở 22/09/2020; '
                   'đổi ngày hệ thống không làm mô hình biết xu hướng năm 2026.')
        clicked = st.button('Tạo 12 gợi ý cho khách này', type='primary', disabled=not customer, key='predict',
                            width='stretch')

with st.expander('Bốn cách tạo gợi ý khác nhau thế nào?'):
    st.markdown('**Lai phân tầng A5 · gợi ý chính (Top-12):** ưu tiên sản phẩm mua lại trong 4 tuần gần nhất, '
                'sau đó bổ sung từ ALS Time30 và cuối cùng danh sách phổ biến 1 tuần.\n\n'
                '**ALS đơn lẻ:** xếp hạng theo điểm từ factor khách và sản phẩm. '
                'Khách chưa có factor được bổ sung bằng sản phẩm phổ biến.\n\n'
                '**Mua lại + phổ biến:** ưu tiên lịch sử gần đây rồi bổ sung sản phẩm phổ biến.\n\n'
                '**Sản phẩm phổ biến:** sản phẩm có nhiều lượt mua trong tuần trước mốc dự đoán. '
                'Các danh sách loại sản phẩm trùng. Điểm ALS không phải xác suất mua.')
    st.caption('Lọc sản phẩm đã mua là tùy chọn khám phá; không dùng kết quả đã lọc để thay thế các chỉ số đánh giá gốc.')
    signal = runs.nb2.get('interaction_signal', {})
    if signal.get('half_life_days'):
        st.caption(f"Tín hiệu thời gian: trọng số của một lượt mua còn một nửa sau {signal['half_life_days']:g} ngày. "
                   'Lịch sử được cắt trước mốc dự đoán; Time30 không có nghĩa chỉ dùng 30 ngày dữ liệu.')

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
    section('02', 'Bộ gợi ý dành riêng cho khách')
    st.info('Bấm **Tạo 12 gợi ý cho khách này** để mô hình tính điểm. Kết quả hiện dưới dạng thẻ sản phẩm tại đây.')
    st.stop()

result = saved[1]
recs, history = result['recommendations'], result['history']
if method in ['als', 'recent_repeat_als_popularity'] and not result['has_factor']:
    st.warning('Khách có trong danh mục nhưng chưa có factor ALS ở mốc này. Danh sách bên dưới dùng sản phẩm phổ biến bổ sung.')

h = history.merge(lookup, on='article_id', how='left', validate='many_to_one') if not history.empty else history
top_group = h['product_group_name'].mode().iloc[0] if not h.empty and h['product_group_name'].notna().any() else '—'
section('02', 'Bộ gợi ý dành riêng cho khách', f"{METHODS[method]} · khách {result['customer_id'][:12]}…")
kpis([
    ('Sản phẩm gợi ý', str(len(recs)), labels[window].split(' · ')[0]),
    ('Lượt mua trước mốc', f'{len(history):,}'.replace(',', '.'), f"đến {ctx['history_end']}"),
    ('Sản phẩm từng mua', str(int(history.article_id.nunique()) if not history.empty else 0), None),
    ('Nhóm mua nhiều nhất', top_group, None),
], accent_first=True)

if not h.empty:
    recent = (h.sort_values('t_dat', ascending=False).drop_duplicates('article_id').head(8))
    st.markdown(f'<div class="hm-compare"><b>Khách đã mua gần đây</b> · {len(recent)} sản phẩm mới nhất trước '
                f'{ctx["cutoff"]}</div>', unsafe_allow_html=True)
    product_strip([{
        'article_id': str(r.article_id), 'name': clean(r.prod_name, 'Sản phẩm'),
        'meta': f"{clean(r.colour_group_name, '—')} · {pd.Timestamp(r.t_dat):%d/%m/%Y}",
        'group': clean(r.product_group_name, ''),
    } for r in recent.itertuples()], images_path)
    st.markdown('<div class="hm-compare"><b>Mô hình gợi ý</b> · 12 sản phẩm cho tuần kế tiếp</div>',
                unsafe_allow_html=True)

max_score = recs['als_score'].max() if recs['als_score'].notna().any() else None
images = {str(a): product_image(images_path, a) for a in recs.article_id}
product_cards([{
    'rank': int(row['rank']), 'article_id': str(row['article_id']),
    'name': clean(row.get('prod_name'), 'Sản phẩm'), 'colour': clean(row.get('colour_group_name'), '—'),
    'group': clean(row.get('product_group_name'), 'Sản phẩm'),
    'source_label': SOURCES.get(row['source'], row['source']), 'source_kind': SOURCE_KIND.get(row['source'], ''),
    'seen': bool(row['purchased_before']),
    'score': None if pd.isna(row['als_score']) else float(row['als_score']),
    'score_ratio': (float(row['als_score']) / max_score) if max_score and pd.notna(row['als_score']) else 0,
    'image': images[str(row['article_id'])],
} for _, row in recs.iterrows()])
st.caption('Điểm ALS dùng để xếp hạng, không phải xác suất mua. '
           + ('Ảnh sản phẩm lấy từ bộ dữ liệu H&M.' if any(images.values())
              else 'Chưa gắn ảnh sản phẩm: trỏ tới thư mục images hoặc file images.zip của bộ H&M trong Thiết lập dữ liệu.'))

section('03', 'Lịch sử mua của khách', f'trước {ctx["cutoff"]}')
if h.empty:
    st.info('Khách chưa có giao dịch trước mốc này.')
else:
    left, right = st.columns([1, 1.4])
    with left:
        groups = h.groupby('product_group_name').size().sort_values(ascending=False).head(6)
        st.bar_chart(groups.rename('Lượt mua'), horizontal=True, sort=False, height=260)
    with right:
        cols = [c for c in ['t_dat', 'article_id', 'prod_name', 'product_group_name', 'colour_group_name'] if c in h.columns]
        h = h.assign(t_dat=pd.to_datetime(h['t_dat']).dt.strftime('%d/%m/%Y'))
        st.dataframe(h[cols].head(100).rename(columns={'t_dat': 'Ngày', 'article_id': 'Mã sản phẩm', 'prod_name': 'Tên',
                     'product_group_name': 'Nhóm', 'colour_group_name': 'Màu'}), hide_index=True, width='stretch', height=260)

c1, c2 = st.columns([1, 3])
with c1:
    st.download_button('Tải danh sách gợi ý CSV', recs.to_csv(index=False).encode('utf-8-sig'),
                       file_name=f'goi_y_{customer[:12]}_{window}.csv', mime='text/csv', width='stretch', on_click='ignore')
with st.expander('Xem bảng chi tiết của 12 gợi ý'):
    st.dataframe(recs, hide_index=True, width='stretch')
