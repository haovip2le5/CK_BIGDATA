"""Local project checks without retraining or calling external AI services."""
import ast
import json
import sys
from pathlib import Path
import pandas as pd
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

def check_ui():
    from streamlit.testing.v1 import AppTest
    app = AppTest.from_file(str(ROOT / 'streamlit_app.py'), default_timeout=90)
    app.session_state['use_ai'] = False
    app.session_state['navigation_page'] = 'Gợi ý sản phẩm'
    app.run()
    assert not app.exception, [e.message for e in app.exception]
    app.button(key='predict').click().run()
    assert not app.exception, [e.message for e in app.exception]
    for page in ('Tra cứu khách hàng', 'Trợ lý hỏi đáp', 'Báo cáo & kiểm chứng'):
        app.sidebar.radio[0].set_value(page).run()
        assert not app.exception, [e.message for e in app.exception]
        if page == 'Tra cứu khách hàng':
            app.text_input(key='cx_query').set_value('000172a9c3').run()
            assert not app.exception, [e.message for e in app.exception]
            app.button(key='cx_predict').click().run()
            assert not app.exception, [e.message for e in app.exception]
        print('UI:', page, 'OK', flush=True)

def check_reports():
    from docx import Document
    from zipfile import ZipFile
    for name in ('scripts/report_source.docx', 'Bai_bao_khoa_hoc_HM_Spark_ALS_A5.docx',
                 'report_1_bo_sung_day_du_da_can_le_A5_LightGBM.docx'):
        with ZipFile(ROOT / name) as archive:
            assert archive.testzip() is None, name
    root = ROOT / 'hm_lgbm_standalone'
    latest = json.loads((root / 'LATEST.json').read_text(encoding='utf-8'))
    frame = pd.read_csv(root / Path(latest['manifest']).parent / 'final_method_comparison.csv')
    doc = Document(ROOT / 'report_1_bo_sung_day_du_da_can_le_A5_LightGBM.docx')
    table = next(t for t in doc.tables if 'MAP@12 (V)' in [c.text for c in t.rows[0].cells])
    assert len(table.rows) == 7, 'Report comparison must contain six methods'
    methods = ('popularity', 'recent_repeat_popularity', 'nb2_als_time30', 'nb2_cascade_hybrid',
               'lgbm_standalone_sources', 'lgbm_standalone_full')
    for row, method in zip(table.rows[1:], methods):
        expected = []
        for window in ('V', 'T'):
            values = frame[(frame.window == window) & (frame.method == method)].iloc[0]
            expected += [f'{values[m]:.5f}'.replace('.', ',') for m in ('map_at_12', 'recall_at_12')]
        assert [c.text for c in row.cells[1:]] == expected, method
    print('Word: 3 valid DOCX files, 24 comparison values match saved output', flush=True)

def main():
    if '--ui-only' in sys.argv:
        check_ui()
        return
    for path in list(ROOT.glob('*.py')) + list((ROOT / 'scripts').glob('*.py')):
        ast.parse(path.read_text(encoding='utf-8-sig'), filename=str(path))
    notebooks = list(ROOT.glob('*.ipynb')) + list((ROOT / 'caitien').glob('*.ipynb'))
    cells = 0
    for path in notebooks:
        notebook = json.loads(path.read_text(encoding='utf-8'))
        for cell in notebook['cells']:
            if cell['cell_type'] == 'code':
                ast.parse(''.join(cell['source']), filename=str(path))
                cells += 1
    print(f'Syntax: {len(notebooks)} notebooks, {cells} code cells', flush=True)

    from hm_demo_data import load_project, load_tables, load_nb1b, predict_customer
    from hm_ui import default_image_source, product_thumbnail
    from hm_assistant import DataTools, answer_offline
    runs = load_project(ROOT)
    tables = load_tables(runs)
    load_nb1b(runs)
    total_checks = 0
    parquet_count = 0
    for name in ('hm_nb1', 'hm_nb1b', 'hm_nb2', 'hm_lgbm_standalone', 'hm_serving'):
        root = ROOT / name
        latest = json.loads((root / 'LATEST.json').read_text(encoding='utf-8'))
        manifest_path = root / latest['manifest']
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        assert latest['status'] == manifest['status'] == 'ready', name
        checks = json.loads((manifest_path.parent / 'checks.json').read_text(encoding='utf-8'))
        assert all(c['passed'] for c in checks), name
        total_checks += len(checks)
        for path in root.rglob('*.parquet'):
            if path.is_file():
                pq.read_metadata(path)
                parquet_count += 1
        print(f'{name}: {manifest["run_id"]}, {len(checks)} checks', flush=True)
    print(f'Output: {total_checks} saved checks, {parquet_count} readable Parquet footers', flush=True)
    check_reports()

    customer = tables['demo'].customer_id.iloc[0]
    source = default_image_source(ROOT)
    for window in ('V', 'T', 'F'):
        for method in ('als', 'recent_repeat_als_popularity', 'recent_repeat_popularity', 'popularity'):
            result = predict_customer(runs, tables['article_lookup'], customer, window, method)
            recs = result['recommendations']
            assert len(recs) == recs.article_id.nunique() == 12
            assert (result['history'].t_dat < pd.Timestamp(result['context']['cutoff'])).all()
            print(f'Predict {window}/{method}: 12 unique, images={sum(bool(product_thumbnail(source, str(a))) for a in recs.article_id)}', flush=True)
    result = predict_customer(runs, tables['article_lookup'], customer, 'F', 'als', True)
    assert not set(result['recommendations'].article_id) & set(result['history'].article_id)

    assistant = DataTools(runs, tables['article_lookup'])
    for question in ('Tổng quan dữ liệu', 'Top 10 sản phẩm bán chạy tuần cuối', 'Tìm sản phẩm tên jacket', f'Dự đoán cho khách {customer}'):
        response = answer_offline(assistant, question)
        assert response.results and not any(r.is_error for r in response.results), question
        print('Offline assistant:', question[:45], 'OK', flush=True)

    if '--ui' in sys.argv:
        check_ui()
    print('PASS', flush=True)

if __name__ == '__main__':
    main()
