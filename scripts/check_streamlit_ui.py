"""Exercise saved-data Streamlit flows without training or external AI calls.

Run with the demo's Python environment. On Windows the runner needs permission
to open asyncio's local socketpair; sandbox blocking can occur before AppTest's
own timeout starts. A separate worker process imposes a hard wall-clock limit.
"""
from __future__ import annotations

import argparse
from datetime import date
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

APP_ROOT = Path(__file__).resolve().parents[1]


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_metadata_hashes(data_root: Path) -> dict[str, str]:
    result = {}
    for name in ('hm_nb1', 'hm_nb1b', 'hm_nb2', 'hm_serving'):
        latest = data_root / name / 'LATEST.json'
        if not latest.is_file():
            continue
        manifest = latest.parent / json.loads(latest.read_text(encoding='utf-8'))['manifest']
        result[str(latest)] = digest(latest)
        result[str(manifest)] = digest(manifest)
        metadata = json.loads(manifest.read_text(encoding='utf-8'))
        for key, value in metadata.get('artifacts', {}).items():
            relative = value.get('path') if isinstance(value, dict) else value
            if 'selection' in key and isinstance(relative, str):
                path = manifest.parent / relative
                if path.is_file():
                    result[str(path)] = digest(path)
    return result


def worker(data_root: Path, report_path: Path) -> int:
    os.environ['HM_PROJECT_ROOT'] = str(data_root)
    sys.path.insert(0, str(APP_ROOT))
    from streamlit.testing.v1 import AppTest
    import pandas as pd
    import pyarrow as pa
    import pyarrow.dataset as ds
    from hm_demo_data import load_project

    records = []
    before = source_metadata_hashes(data_root)

    def check(name, ok, details=None):
        record = {'check': name, 'passed': bool(ok), 'details': details}
        records.append(record)
        print(json.dumps(record, ensure_ascii=False, default=str), flush=True)
        if not ok:
            raise AssertionError(name)

    def run_app(name):
        started = time.perf_counter()
        app.run(timeout=90)
        check(name, not app.exception, {
            'seconds': round(time.perf_counter() - started, 3),
            'exceptions': [e.message for e in app.exception],
        })

    report = {'test': 'Streamlit AppTest', 'external_AI_calls': False,
              'full_training_executed': False, 'data_root': str(data_root)}
    try:
        runs = load_project(data_root)
        transactions = ds.dataset(runs.nb1_artifact('transactions'), format='parquet', partitioning='hive')

        def independent_scope(start, end, channel=None, group=None):
            expr = ((ds.field('t_dat') >= pa.scalar(start, type=pa.date32()))
                    & (ds.field('t_dat') <= pa.scalar(end, type=pa.date32())))
            if channel is not None:
                expr &= ds.field('sales_channel_id') == channel
            if group is not None:
                catalog = pd.read_parquet(runs.nb1_artifact('articles'), columns=['article_id', 'product_group_name'])
                ids = catalog.loc[catalog.product_group_name == group, 'article_id'].tolist()
                expr &= ds.field('article_id').isin(ids)
            return expr

        print(json.dumps({'step': 'starting AppTest', 'path': str(APP_ROOT / 'streamlit_app.py')}), flush=True)
        app = AppTest.from_file(str(APP_ROOT / 'streamlit_app.py'), default_timeout=90)
        app.session_state['use_ai'] = False
        app.session_state['project_root'] = str(data_root)
        run_app('initial_analytics_page')
        check('five_navigation_pages', app.radio(key='navigation_page').options == [
            'Phân tích giao dịch', 'Gợi ý sản phẩm', 'Tra cứu khách hàng', 'Trợ lý hỏi đáp', 'Báo cáo & kiểm chứng'])
        check('analytics_is_default_page', app.radio(key='navigation_page').value == 'Phân tích giao dịch')
        initial = app.session_state['analytics_result']
        expected = transactions.count_rows(filter=independent_scope(date(2020, 9, 16), date(2020, 9, 22)))
        check('analytics_default_7_day_count_matches_warehouse', initial['rows'] == expected,
              {'rows': initial['rows'], 'expected': expected})

        app.date_input(key='analytics_dates').set_value((date(2020, 9, 20), date(2020, 9, 22)))
        app.selectbox(key='analytics_channel').set_value('Kênh 1')
        app.button(key='analytics_apply').click()
        run_app('analytics_apply_dates_and_channel')
        scope = transactions.to_table(filter=independent_scope(date(2020, 9, 20), date(2020, 9, 22), 1),
                                      columns=['customer_id', 'article_id']).to_pandas()
        result = app.session_state['analytics_result']
        check('analytics_filtered_KPIs_match_warehouse', result['rows'] == len(scope)
              and result['customers'] == scope.customer_id.nunique()
              and result['articles'] == scope.article_id.nunique(),
              {'rows': result['rows'], 'customers': result['customers'], 'articles': result['articles']})
        app.selectbox(key='analytics_group').set_value('Accessories')
        app.button(key='analytics_apply').click()
        run_app('analytics_apply_product_group')
        expected = transactions.count_rows(filter=independent_scope(date(2020, 9, 20), date(2020, 9, 22), 1, 'Accessories'))
        check('analytics_group_filter_matches_warehouse', app.session_state['analytics_result']['rows'] == expected,
              {'expected_rows': expected})
        applied = tuple(app.session_state['analytics_applied'])
        app.date_input(key='analytics_dates').set_value((date(2020, 9, 20),))
        app.button(key='analytics_apply').click()
        run_app('analytics_partial_date_selection')
        check('partial_date_selection_keeps_previous_scope', tuple(app.session_state['analytics_applied']) == applied
              and any('Chọn đủ' in item.value for item in app.warning))

        app.radio(key='navigation_page').set_value('Gợi ý sản phẩm')
        run_app('recommendation_page')
        check('default_recommender_is_cascade_hybrid', app.selectbox(key='predict_method').value == 'recent_repeat_als_popularity')
        app.radio(key='customer_mode').set_value('Chọn khách mẫu')
        app.button(key='predict').click()
        run_app('cascade_hybrid_final_prediction')
        predicted = app.session_state['prediction'][1]
        recs = predicted['recommendations']
        check('cascade_hybrid_final_12_unique', len(recs) == recs.article_id.nunique() == 12)
        check('final_model_references_same_A5_run', predicted['context']['run_id'] == runs.serving['run_id']
              and runs.serving['nb2_run_id'] == runs.nb2['run_id'])
        app.selectbox(key='predict_window').set_value('T')
        run_app('change_prediction_window')
        check('old_prediction_hidden_after_window_change', not any('class="hm-grid"' in item.value for item in app.markdown))
        app.button(key='predict').click()
        run_app('ALS_test_prediction')
        check('test_model_cutoff', app.session_state['prediction'][1]['context']['history_end'] == '2020-09-15')
        app.checkbox(key='exclude_seen').set_value(True)
        run_app('change_exclude_seen')
        app.button(key='predict').click()
        run_app('prediction_exclude_seen')
        predicted = app.session_state['prediction'][1]
        check('exclude_seen_no_previous_purchases', not set(predicted['recommendations'].article_id)
              & set(predicted['history'].article_id))
        app.radio(key='customer_mode').set_value('Nhập mã khách cụ thể')
        run_app('manual_customer_mode')
        app.text_input(key='manual_customer').set_value('khach_khong_hop_le')
        run_app('commit_invalid_customer_input')
        app.button(key='predict').click()
        run_app('invalid_customer_does_not_crash')
        check('invalid_customer_visible_error', any('Không tìm thấy' in item.value for item in app.error))

        app.radio(key='navigation_page').set_value('Tra cứu khách hàng')
        run_app('customer_page')
        app.text_input(key='cx_query').set_value('000172a9c3')
        run_app('customer_prefix_lookup')
        check('customer_lookup_has_transaction_table', bool(app.dataframe))
        app.button(key='cx_predict').click()
        run_app('customer_page_ALS_prediction')
        check('customer_page_has_12_recommendations', len(app.session_state['cx_prediction'][1]['recommendations']) == 12)

        app.radio(key='navigation_page').set_value('Trợ lý hỏi đáp')
        run_app('offline_chat_page')
        check('offline_default_no_API', app.toggle(key='use_ai').value is False)
        for question, expected_text in [
            ('Top 3 sản phẩm bán chạy ngày 31/02/2020', 'ngày'),
            ('Top 3 sản phẩm bán chạy tuần cuối kênh 3', 'kênh'),
            ('Số lượt mua từ 01/01/2021 đến 31/01/2021 theo kênh', 'Dữ liệu chỉ có'),
        ]:
            app.chat_input[0].set_value(question)
            run_app('offline_question_' + question)
            last = app.session_state['chat_messages'][-1]
            check('offline_validation_response_' + question, expected_text.lower() in last['text'].lower()
                  and not last.get('results'), last['text'])
        app.chat_input[0].set_value('Tổng quan dữ liệu')
        run_app('offline_valid_overview')
        check('offline_overview_has_source_result', bool(app.session_state['chat_messages'][-1].get('results')))

        app.radio(key='navigation_page').set_value('Báo cáo & kiểm chứng')
        run_app('report_page_all_tabs')
        check('report_has_three_tabs', len(app.tabs) == 3)
        score_table = app.tabs[2].dataframe[0].value
        check('report_scores_match_word_columns', list(score_table.columns) == [
            'Phương pháp', 'MAP@12 (V)', 'Recall@12 (V)', 'MAP@12 (T)', 'Recall@12 (T)'
        ])
        if runs.nb2['run_id'] == '20261121T060945Z_0f0cbf88':
            check('report_scores_show_original_als_scale', score_table.iloc[2].tolist() == [
                'ALS A5', '0,01822', '0,03880', '0,01923', '0,04599'
            ])
        if data_root == APP_ROOT and len(score_table) == 6:
            check('report_includes_both_lightgbm_comparisons', score_table['Phương pháp'].tolist()[-2:] == [
                'LightGBM 13 đặc trưng', 'LightGBM 37 đặc trưng'
            ] and score_table.iloc[-1].tolist()[1:] == ['0,02969', '0,05514', '0,02671', '0,05977'])
        check('no_external_AI_used', all(message.get('engine', '').find('offline') >= 0
              for message in app.session_state['chat_messages'] if message['role'] == 'assistant'))
        app.radio(key='navigation_page').set_value('Phân tích giao dịch')
        run_app('analytics_navigation_roundtrip')
        check('analytics_controls_rehydrate_applied_scope',
              tuple(app.date_input(key='analytics_dates').value) == (date(2020, 9, 20), date(2020, 9, 22))
              and app.selectbox(key='analytics_channel').value == 'Kênh 1'
              and app.selectbox(key='analytics_group').value == 'Accessories')
        article = app.session_state['analytics_result']['products'].iloc[0]['article_id']
        kpi_rows = app.session_state['analytics_result']['rows']
        app.text_input(key='analytics_article_query').set_value(article)
        app.button(key='analytics_detail_apply').click()
        run_app('analytics_preview_product_search')
        preview = app.session_state['analytics_preview']
        check('preview_search_respects_scope_and_keeps_KPIs', len(preview) > 0
              and set(preview.article_id) == {article} and set(preview.sales_channel_id) == {1}
              and all(date(2020, 9, 20) <= d <= date(2020, 9, 22) for d in preview.t_dat)
              and app.session_state['analytics_result']['rows'] == kpi_rows)
        app.date_input(key='analytics_dates').set_value((date(2020, 9, 21), date(2020, 9, 22)))
        app.button(key='analytics_apply').click()
        run_app('analytics_change_main_scope_with_preview_search')
        preview = app.session_state['analytics_preview']
        check('preview_search_controls_and_results_stay_consistent',
              app.text_input(key='analytics_article_query').value == article
              and app.session_state['analytics_detail_applied'][2] == article
              and all(a == article for a in preview.article_id)
              and all(date(2020, 9, 21) <= d <= date(2020, 9, 22) for d in preview.t_dat))
        check('saved_source_metadata_unchanged', before == source_metadata_hashes(data_root))
        report['passed'] = True
    except BaseException as error:
        report['passed'] = False
        report['error'] = f'{type(error).__name__}: {error}'
        raise
    finally:
        report['checks'] = records
        report['checks_count'] = len(records)
        report['source_metadata_hashes_before'] = before
        report['source_metadata_hashes_after'] = source_metadata_hashes(data_root)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding='utf-8')
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--worker', action='store_true')
    parser.add_argument('--data-root', type=Path, default=APP_ROOT)
    parser.add_argument('--output', type=Path, default=APP_ROOT.parent / 'tmp/streamlit_update_20261123/ui_report.json')
    parser.add_argument('--timeout', type=int, default=240)
    args = parser.parse_args()
    if args.worker:
        return worker(args.data_root.resolve(), args.output.resolve())
    command = [sys.executable, '-X', 'utf8', str(Path(__file__).resolve()), '--worker', '--data-root', str(args.data_root.resolve()),
               '--output', str(args.output.resolve())]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    log_path = args.output.with_suffix('.log')
    with log_path.open('w', encoding='utf-8') as log:
        process = subprocess.Popen(command, cwd=APP_ROOT, stdout=log, stderr=subprocess.STDOUT)
        try:
            returncode = process.wait(timeout=args.timeout)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
            print(f'Worker exceeded {args.timeout}s; log: {log_path}', flush=True)
            return 124
    print(log_path.read_text(encoding='utf-8', errors='replace'), end='')
    print(f'UI report: {args.output.resolve()}')
    return returncode


if __name__ == '__main__':
    raise SystemExit(main())
