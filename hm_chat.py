"""Chat page: ask questions about the transaction store; predictions run only on a button click."""

from __future__ import annotations

import os

import pandas as pd
import streamlit as st

from hm_assistant import (CLAUDE_MODEL, GEMINI_ENV_KEYS, GEMINI_RETRY_NEXT_MODEL, METHODS, WINDOWS, Answer,
                          DataTools, answer_claude, answer_gemini, answer_offline, claude_client, gemini_client,
                          pick_gemini_models)
from hm_demo_data import ProjectRuns, model_context, predict_customer
from hm_ui import hero, product_cards, product_strip, product_thumbnail, section, side_label

SUGGESTIONS = [
    "Tổng quan dữ liệu",
    "Top 10 sản phẩm bán chạy tuần cuối",
    "Số lượt mua tháng 8/2020 theo kênh",
    "Xu hướng giao dịch theo tháng năm 2019",
    "Tìm sản phẩm tên jacket",
    "Lịch sử mua của khách 000172a9c3",
    "Dự đoán cho khách 000172a9c3",
]
SOURCES = {"als": "ALS tính điểm", "recent_repeat": "Mua lại gần đây",
           "popularity": "Phổ biến", "popularity_fill": "Phổ biến bổ sung"}
TIME_AXES = {"Tháng", "Ngày", "Tuần bắt đầu"}
CHAT_SETTING_DEFAULTS = {
    "use_ai": False,
    "ai_key": "",
    "gemini_model": "",
}


def _save_chat_setting(key: str) -> None:
    if key not in st.session_state:
        return
    value = st.session_state[key]
    backup = f"_chat_{key}"
    if key in ("ai_key", "gemini_model") and st.session_state.get(backup) != value:
        st.session_state.pop("gemini_active", None)
    st.session_state[backup] = value


def _sync_chat_settings() -> None:
    """Keep chat AI settings across Streamlit page navigation.

    Streamlit drops unrendered widget keys whenever another page renders; mirror
    the latest values in non-widget keys and rehydrate them on return.
    """
    for key, default in CHAT_SETTING_DEFAULTS.items():
        backup = f"_chat_{key}"
        if key in st.session_state:
            _save_chat_setting(key)
        else:
            st.session_state.setdefault(backup, default)
            st.session_state[key] = st.session_state[backup]


@st.cache_resource(show_spinner=False)
def get_tools(root: str, nb1_run_id: str, nb2_run_id: str, serving_run_id: str | None,
              _runs: ProjectRuns, _lookup: pd.DataFrame) -> DataTools:
    return DataTools(_runs, _lookup)


@st.cache_data(show_spinner="Đang tìm mô hình Gemini phù hợp với key…", ttl=3600)
def _gemini_models(key_fingerprint: str, _client, preferred: str, cache_version: int = 3) -> list[str]:
    # key_fingerprint is only a cache key (never the key itself).
    return pick_gemini_models(_client, preferred or None)


def _provider() -> tuple[tuple[str, object, str] | None, str]:
    """Pick the AI provider: the sidebar key first, then environment variables.

    Gemini keys start with 'AIza', Anthropic keys with 'sk-ant'. Returns (provider, note);
    provider is None for offline mode and note says why.
    """
    if not st.session_state.get("use_ai", False):
        return None, "đã tắt AI"
    key = _clean_key(st.session_state.get("ai_key") or "")
    is_claude_key = key.startswith("sk-ant")
    if (key and not is_claude_key) or (not key and any(os.environ.get(k) for k in GEMINI_ENV_KEYS)):
        client = gemini_client(key or None)
        if client is None:
            return None, "chưa cài thư viện google-genai"
        try:
            models = _gemini_models((key or "env")[-6:], client, st.session_state.get("gemini_model", "").strip())
        except Exception as exc:  # invalid key, no network, quota: fall back to offline with the reason
            return None, "không dùng được key Gemini: " + _gemini_error(exc)
        active = st.session_state.get("gemini_active")
        if active in models:  # keep using the model that last answered successfully
            models = [active] + [m for m in models if m != active]
        return ("gemini", client, models), ""
    client = claude_client(key or None)
    if client is not None:
        return ("claude", client, CLAUDE_MODEL), ""
    return None, "chưa có API key"


def _clean_key(raw: str) -> str:
    """Tolerate common paste mistakes: spaces/newlines, quotes, or a whole `NAME=value` line."""
    key = raw.strip()
    if "=" in key and not key.startswith(("sk-ant", "AIza")):
        key = key.rsplit("=", 1)[-1]
    return "".join(key.split()).strip("\"'`")


def _gemini_error(exc: Exception, model_name: str = "") -> str:
    code = getattr(exc, "code", None)
    detail = (getattr(exc, "message", None) or str(exc) or "").strip().replace("\n", " ")[:220]
    tag = f"[{model_name}] " if model_name else ""
    print(f"[Gemini] {tag}{type(exc).__name__} {code}: {detail}", flush=True)  # full reason in the terminal
    if code in (401, 403) or (code == 400 and "api key" in detail.lower()):
        return "key không hợp lệ hoặc chưa bật Gemini API"
    if code in (400, 404):
        return f"Gemini từ chối yêu cầu ({code}: {detail})"
    if code == 429:
        return "đã hết hạn mức miễn phí, thử lại sau ít phút"
    if code in (500, 502, 503, 504):
        return "máy chủ Gemini đang quá tải, thử lại sau ít phút"
    if code is not None:
        return f"Gemini báo lỗi {code}"
    return "không kết nối được tới Google" if "connect" in type(exc).__name__.lower() else type(exc).__name__


def _render_result(result, msg_idx: int, res_idx: int, runs: ProjectRuns, lookup: pd.DataFrame) -> None:
    if result.is_error:
        st.warning(result.text)
        return
    if result.frame is not None and not result.frame.empty:
        st.caption("🔎 " + result.title)
        _gallery(result.frame)
        if result.chart and len(result.frame) > 1:
            x, y = result.chart["x"], result.chart["y"]
            if x in TIME_AXES:
                st.line_chart(result.frame, x=x, y=y, height=260)
            else:
                st.bar_chart(result.frame, x=x, y=y, horizontal=True, sort=False,
                             height=min(60 + 28 * len(result.frame), 520))
        has_gallery = {"Mã sản phẩm", "Tên"} <= set(result.frame.columns)
        with st.expander(f"Bảng dữ liệu ({len(result.frame)} dòng)",
                         expanded=result.chart is None and not has_gallery):
            st.dataframe(result.frame, hide_index=True, width="stretch")
    if result.action:
        _render_prediction(result.action, msg_idx, res_idx, runs, lookup)


def _gallery(frame: pd.DataFrame, limit: int = 12) -> None:
    """Image tiles above product tables (top sellers, search results, customer history)."""
    if not {"Mã sản phẩm", "Tên"} <= set(frame.columns):
        return
    rows = frame.drop_duplicates("Mã sản phẩm").head(limit)
    items = []
    for _, r in rows.iterrows():
        meta = " · ".join(str(r[c]) for c in ("Màu",) if c in r and pd.notna(r[c]))
        if "Lượt mua" in r:
            meta += f" · {int(r['Lượt mua']):,} lượt".replace(",", ".")
        elif "Lượt mua (toàn bộ)" in r:
            meta += f" · {int(r['Lượt mua (toàn bộ)']):,} lượt".replace(",", ".")
        elif "Ngày" in r:
            meta += f" · {pd.Timestamp(r['Ngày']):%d/%m/%Y}"
        items.append({"article_id": r["Mã sản phẩm"], "name": str(r["Tên"]), "meta": meta,
                      "group": str(r.get("Nhóm", "") or ""), "tag": f"#{int(r['Hạng'])}" if "Hạng" in r else None})
    product_strip(items, st.session_state.get("image_root"))


def _render_prediction(action: dict, msg_idx: int, res_idx: int, runs: ProjectRuns, lookup: pd.DataFrame) -> None:
    store = st.session_state.setdefault("chat_predictions", {})
    try:
        context = model_context(runs, action["window"])
    except ValueError as exc:
        st.warning(str(exc))
        return
    key = f"{msg_idx}:{res_idx}:{context['run_id']}"
    with st.container(border=True):
        st.markdown(f"**Dự đoán 12 sản phẩm** · khách `{action['customer_id'][:16]}…` · "
                    f"{WINDOWS[action['window']]} · {METHODS[action['method']]}")
        if key not in store:
            st.caption("Mô hình chưa chạy. Bấm nút để đọc lịch sử khách và tính điểm sản phẩm.")
            if st.button("▶ Chạy dự đoán", key=f"run_pred_{key}", type="primary"):
                with st.spinner("Đang chạy mô hình…"):
                    try:
                        result = predict_customer(runs, lookup, action["customer_id"], action["window"], action["method"])
                    except (OSError, ValueError, KeyError) as exc:
                        store[key] = {"error": str(exc)}
                    else:
                        store[key] = {"recs": result["recommendations"], "has_factor": result["has_factor"],
                                      "history_rows": len(result["history"]), "context": result["context"]}
                st.rerun()
            return
        saved = store[key]
        if "error" in saved:
            st.error(saved["error"])
            return
        ctx = saved["context"]
        if action["method"] in ("als", "recent_repeat_als_popularity") and not saved["has_factor"]:
            st.warning("Khách chưa có factor ALS ở mốc này; phần còn trống được bổ sung bằng sản phẩm phổ biến.")
        st.caption(f"Mô hình học đến {ctx['history_end']} (run {ctx['run_id']}). "
                   f"Khách có {saved['history_rows']} lượt mua trước mốc. Điểm ALS dùng để xếp hạng, không phải xác suất.")
        recs = saved["recs"].copy()
        source = st.session_state.get("image_root")
        best = recs["als_score"].max() if recs["als_score"].notna().any() else None
        product_cards([{
            "rank": int(r["rank"]), "article_id": str(r["article_id"]),
            "name": str(r["prod_name"]) if pd.notna(r["prod_name"]) else "Sản phẩm",
            "colour": str(r["colour_group_name"]) if pd.notna(r["colour_group_name"]) else "—",
            "group": str(r["product_group_name"]) if pd.notna(r["product_group_name"]) else "Sản phẩm",
            "source_label": SOURCES.get(r["source"], r["source"]),
            "source_kind": {"als": "als", "recent_repeat": "repeat"}.get(r["source"], ""),
            "seen": bool(r["purchased_before"]),
            "score": None if pd.isna(r["als_score"]) else float(r["als_score"]),
            "score_ratio": float(r["als_score"]) / best if best and pd.notna(r["als_score"]) else 0,
            "image": product_thumbnail(source, str(r["article_id"])),
        } for _, r in recs.iterrows()])
        recs["Nguồn"] = recs["source"].map(lambda s: SOURCES.get(s, s))
        view = recs[["rank", "article_id", "prod_name", "product_group_name", "colour_group_name",
                     "Nguồn", "purchased_before", "als_score"]].rename(columns={
            "rank": "Hạng", "article_id": "Mã sản phẩm", "prod_name": "Tên", "product_group_name": "Nhóm",
            "colour_group_name": "Màu", "purchased_before": "Đã từng mua", "als_score": "Điểm ALS"})
        view["Điểm ALS"] = view["Điểm ALS"].map(lambda v: "–" if pd.isna(v) else f"{v:.4f}")
        with st.expander("Bảng chi tiết 12 gợi ý"):
            st.dataframe(view, hide_index=True, width="stretch", height=458)


def render_chat(runs: ProjectRuns, lookup: pd.DataFrame) -> None:
    _sync_chat_settings()
    tools = get_tools(str(runs.root), runs.nb1["run_id"], runs.nb2["run_id"],
                      runs.serving["run_id"] if runs.serving else None, runs, lookup)
    messages = st.session_state.setdefault("chat_messages", [])

    with st.sidebar:
        side_label("Chế độ hỏi đáp")
        st.toggle("Dùng AI khi có API key", key="use_ai", on_change=_save_chat_setting, args=("use_ai",))
        with st.expander("Kết nối AI (tùy chọn)", expanded=False):
            st.text_input("API key Gemini hoặc Claude (sk-ant…)", type="password", key="ai_key",
                          on_change=_save_chat_setting, args=("ai_key",),
                          help="Chỉ giữ trong phiên làm việc này. Có thể đặt biến môi trường GEMINI_API_KEY "
                               "hoặc ANTHROPIC_API_KEY. Bật AI để dùng kết nối này.")
            st.text_input("Mô hình Gemini (để trống = tự chọn)", key="gemini_model",
                          on_change=_save_chat_setting, args=("gemini_model",),
                          placeholder="Để trống hoặc vd: gemini-3.5-flash-lite")
            st.caption("Khi bật AI, câu hỏi và kết quả truy vấn rút gọn được gửi đến nhà cung cấp đã chọn.")
        if st.button("Xoá cuộc trò chuyện"):
            for k in ("chat_messages", "claude_history", "gemini_history", "chat_predictions"):
                st.session_state.pop(k, None)
            st.rerun()

    provider, note = _provider()
    if provider is not None:
        engine_chip = ("Chế độ", f"Gemini · {provider[2][0]}" if provider[0] == "gemini" else f"Claude · {provider[2]}")
    else:
        engine_chip = ("Chế độ", "Offline · theo quy tắc")
    hero("Trợ lý hỏi đáp · Kho giao dịch H&M",
         "Hỏi dữ liệu bằng câu tự nhiên",
         "Tra cứu giao dịch, khách hàng và sản phẩm bằng tiếng Việt. Chế độ offline nhận diện các mẫu câu đã hỗ trợ "
         "và đọc dữ liệu từ kho NB1; kết nối AI là tùy chọn để hiểu cách diễn đạt linh hoạt hơn.",
         [engine_chip, ("Dữ liệu", "20/09/2018 → 22/09/2020"), ("Dự đoán", "chạy khi bấm nút")])
    if provider is not None:
        backups = provider[2][1:] if provider[0] == "gemini" else []
        st.success("Đã cấu hình kết nối AI." + (f" Mô hình dự phòng: {', '.join(backups)}." if backups else ""))
        st.caption("Đối chiếu phần diễn giải với bảng dữ liệu và phạm vi truy vấn đi kèm.")
    else:
        st.info(f"Chế độ offline ({note}): hiểu các kiểu câu hỏi tiếng Việt thường gặp. "
                "Không cần API key; chọn câu hỏi mẫu hoặc dùng ngày DD/MM/YYYY, kênh 1 hoặc 2.")

    pending = None
    section("?", "Gợi ý câu hỏi", "bấm để hỏi ngay")
    with st.container(key="suggestions"):
        cols = st.columns(2)
        for i, suggestion in enumerate(SUGGESTIONS):
            if cols[i % 2].button(suggestion, key=f"suggest_{i}", width="stretch"):
                pending = suggestion

    for i, message in enumerate(messages):
        with st.chat_message(message["role"]):
            st.markdown(message["text"])
            for j, result in enumerate(message.get("results", [])):
                _render_result(result, i, j, runs, lookup)
            if message.get("results"):
                st.caption("Nguồn: kho giao dịch NB1 · xem khoảng ngày trong kết quả truy vấn.")
            if message.get("engine"):
                st.caption("Trả lời bởi " + message["engine"])

    question = st.chat_input("Hỏi về giao dịch, khách hàng, sản phẩm… hoặc yêu cầu dự đoán cho một khách") or pending
    if not question:
        return
    messages.append({"role": "user", "text": question})
    with st.chat_message("user"):
        st.markdown(question)
    with st.chat_message("assistant"):
        with st.spinner("Đang tra cứu…"):
            answer, engine = _answer(provider, tools, question)
    messages.append({"role": "assistant", "text": answer.text, "results": answer.results, "engine": engine})
    st.rerun()


def _answer(provider, tools: DataTools, question: str) -> tuple[Answer, str]:
    if provider is None:
        return answer_offline(tools, question), "bộ hiểu câu hỏi offline"
    name, client, model = provider
    if name == "gemini":
        history = st.session_state.setdefault("gemini_history", [])
        note, tried = "", []
        for i, candidate in enumerate(model):
            # A fallback model starts a fresh history: thought signatures belong to the model that wrote them.
            turn_history = history if i == 0 else []
            try:
                answer = answer_gemini(client, candidate, tools, turn_history, question)
            except Exception as exc:  # APIError / network
                note = _gemini_error(exc, candidate)
                tried.append(candidate)
                if getattr(exc, "code", None) in GEMINI_RETRY_NEXT_MODEL:
                    continue  # overloaded or out of quota on this model: try the next one
                break
            st.session_state["gemini_history"] = turn_history
            st.session_state["gemini_active"] = candidate
            if tried:
                answer.text = f"_({', '.join(tried)} đang bận; đã dùng {candidate}.)_\n\n" + answer.text
            return answer, f"Gemini ({candidate})"
        if len(tried) > 1:
            note += f" trên cả {len(tried)} mô hình"
    else:
        note = _claude_answer_error(client, tools, question)
        if isinstance(note, tuple):
            return note
    answer = answer_offline(tools, question)
    answer.text = f"_({note}; đã chuyển sang chế độ offline.)_\n\n" + answer.text
    return answer, "bộ hiểu câu hỏi offline"


def _claude_answer_error(client, tools: DataTools, question: str):
    """Answer with Claude; return (Answer, engine) on success or an error note string."""
    import anthropic
    history = st.session_state.setdefault("claude_history", [])
    try:
        return answer_claude(client, tools, history, question), f"Claude ({CLAUDE_MODEL})"
    except anthropic.AuthenticationError:
        note = "API key không hợp lệ"
    except anthropic.RateLimitError:
        note = "Claude đang quá tải hoặc hết hạn mức"
    except anthropic.APIStatusError as exc:
        note = f"Claude báo lỗi {exc.status_code}"
    except anthropic.APIConnectionError:
        note = "không kết nối được tới Claude"
    except TypeError:
        note = "chưa có thông tin xác thực Anthropic"
    return note
