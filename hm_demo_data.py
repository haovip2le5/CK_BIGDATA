"""Read the saved H&M NB1/NB2 runs for the local demo app.

Live inference uses saved ALS factors. Customer history and weekly popularity are filtered scans; no model fitting occurs.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.dataset as ds


@dataclass(frozen=True)
class ProjectRuns:
    root: Path
    nb1_root: Path
    nb1_run: Path
    nb1: dict
    nb2_root: Path
    nb2_run: Path
    nb2: dict
    serving_root: Path | None = None
    serving_run: Path | None = None
    serving: dict | None = None
    serving_warning: str | None = None

    def nb1_artifact(self, name: str) -> Path:
        return safe_path(self.nb1_root, self.nb1["artifacts"][name]["path"])

    def nb2_artifact(self, name: str) -> Path:
        return safe_path(self.nb2_run, self.nb2["artifacts"][name]["path"])


def safe_path(root: Path, relative: str) -> Path:
    """Resolve a manifest path without allowing it to leave its output root."""
    path = Path(relative)
    if path.is_absolute():
        raise ValueError(f"Expected a relative artifact path: {relative}")
    resolved_root = root.resolve()
    result = (resolved_root / path).resolve()
    if not result.is_relative_to(resolved_root):
        raise ValueError(f"Artifact path leaves output root: {relative}")
    if not result.exists():
        raise FileNotFoundError(result)
    return result


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _load_run(root: Path) -> tuple[Path, dict]:
    latest = read_json(root / "LATEST.json")
    manifest_path = safe_path(root, latest["manifest"])
    manifest = read_json(manifest_path)
    if latest.get("status") != "ready" or manifest.get("status") != "ready":
        raise ValueError(f"Output is not ready: {root}")
    if manifest.get("all_checks_passed") is not True:
        raise ValueError(f"Output has failed checks: {manifest_path}")
    return manifest_path.parent, manifest


def load_project(root: str | Path | None = None) -> ProjectRuns:
    if root is None:
        root = os.environ.get("HM_PROJECT_ROOT") or Path(__file__).resolve().parent
    project_root = Path(root).resolve()
    nb1_root = project_root / "hm_nb1"
    nb2_root = project_root / "hm_nb2"
    nb1_run, nb1 = _load_run(nb1_root)
    nb2_run, nb2 = _load_run(nb2_root)

    if nb2.get("schema_version") != "hm_recommendations_v1":
        raise ValueError("Unsupported NB2 recommendation schema")
    if nb2.get("nb1_run_id") != nb1.get("run_id"):
        raise ValueError("NB2 does not reference the selected NB1 run")
    for key in ("data_version", "mapping_version"):
        if nb2.get(key) != nb1.get(key):
            raise ValueError(f"NB1/NB2 {key} mismatch")
    if nb2.get("input_nb1_protocol") != nb1.get("protocol"):
        raise ValueError("NB2 input protocol does not match NB1")
    if not nb2.get("test_executed") or set(nb2.get("windows", [])) != {"V", "T"}:
        raise ValueError("NB2 validation/test output is incomplete")

    serving_root = project_root / "hm_serving"
    serving_run = serving = None
    serving_warning = None
    if (serving_root / "LATEST.json").is_file():
        serving_run, serving = _load_run(serving_root)
        if serving.get("schema_version") != "hm_serving_v1":
            raise ValueError("Unsupported final model schema")
        if (serving.get("nb1_run_id") != nb1["run_id"]
                or serving.get("nb2_run_id") != nb2["run_id"]
                or serving.get("selection_lock_sha256") != nb2["selection_lock_sha256"]
                or any(serving.get(key) != nb1.get(key) for key in ("data_version", "mapping_version"))):
            serving_warning = (
                "hm_serving hiện thuộc một lần chạy NB2 khác. Đã tắt mốc F để tránh ghép "
                "nhầm mô hình; hãy chạy lại Train_Final với gói hm_nb2 đang được chọn."
            )
            serving_run = serving = None
    runs = ProjectRuns(project_root, nb1_root, nb1_run, nb1, nb2_root, nb2_run, nb2,
                       serving_root if serving else None, serving_run, serving, serving_warning)
    for name in ("transactions", "cohort", "user_map", "item_map", "articles", "protocol", "demo_history"):
        runs.nb1_artifact(name)
    for name in nb2["artifacts"]:
        runs.nb2_artifact(name)
    lock = runs.nb2_artifact("selection_lock")
    if hashlib.sha256(lock.read_bytes()).hexdigest() != nb2["selection_lock_sha256"]:
        raise ValueError("Selection lock checksum does not match NB2 manifest")
    if str(nb2.get("experiment_variant", "")).startswith("A5_"):
        selection = read_json(lock)
        if (selection.get("selected_candidate_id") != nb2.get("selected_candidate_id")
                or selection.get("selected_als_params") != nb2.get("selected_als_params")
                or selection.get("interaction_signal") != nb2.get("interaction_signal")):
            raise ValueError("A5 selection lock does not match its manifest")
        for window in ("V", "T"):
            model = safe_path(nb2_run, nb2["models"][window])
            if not model.is_dir() or any(
                not (model / factor).is_dir() or not next((model / factor).rglob("*.parquet"), None)
                for factor in ("userFactors", "itemFactors")
            ):
                raise ValueError(f"A5 model {window} is incomplete")
    return runs


def load_nb1b(runs: ProjectRuns) -> dict | None:
    """Read the optional NB1B output (incremental load, transaction log, lookup layouts).

    Returns None when hm_nb1b is absent so the app still works with NB1/NB2 only.
    """
    nb1b_root = runs.root / "hm_nb1b"
    if not (nb1b_root / "LATEST.json").is_file():
        return None
    _, manifest = _load_run(nb1b_root)
    reference = manifest.get("nb1_reference", {})
    if reference.get("run_id") != runs.nb1["run_id"] or reference.get("data_version") != runs.nb1["data_version"]:
        raise ValueError("NB1B tham chiếu một lần chạy NB1 khác lần đang xem")
    artifacts = manifest["artifacts"]

    def artifact(name: str) -> Path:
        return safe_path(nb1b_root, artifacts[name])

    return {
        "manifest": manifest,
        "summary": read_json(artifact("summary")),
        "checks": pd.DataFrame(read_json(artifact("checks"))),
        "ingest_log": pd.read_csv(artifact("ingest_log")),
        "txn_log": pd.read_csv(artifact("txn_log_summary")),
        "incremental": pd.read_csv(artifact("incremental_vs_full")),
        "layout_medians": pd.read_csv(artifact("layout_benchmark_medians")),
        "layout_storage": pd.read_csv(artifact("layout_storage")),
        "lookup_footer": pd.read_csv(artifact("lookup_footer_stats")),
        "pruning_A": pd.read_csv(artifact("query_A_pruning")),
    }


LIGHTGBM_COMPARISON_METHODS = ("lgbm_standalone_sources", "lgbm_standalone_full")


def load_lightgbm_comparison(runs: ProjectRuns, nb2_metrics: pd.DataFrame) -> pd.DataFrame | None:
    """Read optional offline comparison scores for the currently displayed NB2 run."""
    root = runs.root / "hm_lgbm_standalone"
    if not (root / "LATEST.json").is_file():
        return None
    run_path, manifest = _load_run(root)
    if (manifest.get("schema_version") != "hm_lgbm_standalone_v1"
            or manifest.get("uses_als") is not False
            or manifest.get("nb1_run_id") != runs.nb1["run_id"]
            or manifest.get("optional_nb2_compare_run_id") != runs.nb2["run_id"]
            or manifest.get("k") != runs.nb2["protocol"]["k"]
            or any(manifest.get(key) != runs.nb1.get(key) for key in ("data_version", "mapping_version"))):
        raise ValueError("Gói LightGBM không khớp với dữ liệu và lần đánh giá A5 đang chọn.")

    csv_path = safe_path(run_path, manifest["artifacts"]["final_method_comparison.csv"]["path"])
    comparison = pd.read_csv(csv_path)
    metric_names = ["map_at_12", "recall_at_12"]
    if not {"window", "method", "n_users", *metric_names}.issubset(comparison.columns):
        raise ValueError("Bảng đối chiếu LightGBM thiếu cột đánh giá.")
    scores = comparison.loc[
        comparison["window"].isin(["V", "T"]) & comparison["method"].isin(LIGHTGBM_COMPARISON_METHODS),
        ["window", "method", "n_users", *metric_names],
    ].copy()
    expected_users = nb2_metrics.loc[nb2_metrics["model"].eq("als") & nb2_metrics["metric"].eq("map_at_12")]
    cohort_sizes = expected_users.set_index("window")["n_users"]
    if (len(scores) != 4 or scores.duplicated(["window", "method"]).any()
            or not scores["n_users"].eq(scores["window"].map(cohort_sizes)).all()):
        raise ValueError("Bảng LightGBM thiếu kết quả hoặc số khách V/T không khớp A5.")
    for metric in metric_names:
        scores[metric] = pd.to_numeric(scores[metric], errors="coerce")
        if not scores[metric].between(0, 1).all():
            raise ValueError("MAP@12 và Recall@12 của LightGBM phải là tỷ lệ từ 0 đến 1.")
    return scores.rename(columns={"method": "model"}).melt(
        id_vars=["window", "model", "n_users"], value_vars=metric_names, var_name="metric", value_name="value"
    )


def load_demo_all(runs: ProjectRuns, demo_base: pd.DataFrame, article_lookup: pd.DataFrame) -> pd.DataFrame:
    """Combine saved A5 demo recommendations with shared V/T customers that have all 6 methods (including LightGBM)."""
    root = runs.root / "hm_lgbm_standalone"
    if not (root / "LATEST.json").is_file():
        return demo_base
    try:
        run_path, manifest = _load_run(root)
        if (manifest.get("schema_version") != "hm_lgbm_standalone_v1"
                or manifest.get("uses_als") is not False
                or manifest.get("nb1_run_id") != runs.nb1["run_id"]
                or manifest.get("optional_nb2_compare_run_id") != runs.nb2["run_id"]):
            return demo_base
        v_lgbm = pd.read_parquet(safe_path(run_path, manifest["window_artifacts"]["V"]["recommendations"]))
        t_lgbm = pd.read_parquet(safe_path(run_path, manifest["window_artifacts"]["T"]["recommendations"]))
    except (OSError, KeyError, TypeError, ValueError):
        return demo_base

    shared_20 = sorted(set(v_lgbm["customer_id"].unique()) & set(t_lgbm["customer_id"].unique()))[:20]
    demo_20 = sorted(demo_base["customer_id"].dropna().unique())
    target_custs = sorted(set(shared_20) | set(demo_20))

    nb2_ds = ds.dataset(runs.nb2_artifact("recommendations"), format="parquet", partitioning="hive")
    nb2_extra = nb2_ds.to_table(filter=ds.field("customer_id").isin(shared_20)).to_pandas()
    nb2_extra = nb2_extra.merge(article_lookup, on="article_id", how="left")
    for col in ("target_window_start", "target_window_end"):
        if col in nb2_extra.columns:
            nb2_extra[col] = nb2_extra[col].astype(str)

    base_cols = list(demo_base.columns)
    combined_a5 = pd.concat([demo_base, nb2_extra[base_cols]], ignore_index=True).drop_duplicates(
        subset=["window", "model", "customer_id", "rank"], keep="first"
    )

    p = runs.nb2["protocol"]
    lgbm_frames = []
    for win, df_l, start_k, end_k in (
        ("V", v_lgbm, "validation_start", "validation_end"),
        ("T", t_lgbm, "test_start", "test_end"),
    ):
        sub = df_l[
            df_l["customer_id"].isin(target_custs) & df_l["method"].isin(LIGHTGBM_COMPARISON_METHODS)
        ].copy()
        if sub.empty:
            continue
        sub = sub.rename(columns={"method": "model"})
        sub["target_window_start"] = str(p[start_k])
        sub["target_window_end"] = str(p[end_k])
        sub["is_fallback"] = False
        sub = sub.merge(article_lookup, on="article_id", how="left")
        lgbm_frames.append(sub[base_cols])

    return pd.concat([combined_a5, *lgbm_frames], ignore_index=True)


def load_metrics_with_lgbm_cohorts(runs: ProjectRuns, nb2_metrics_df: pd.DataFrame) -> pd.DataFrame:
    """Append cohort-level V/T metrics for LightGBM standalone methods when available."""
    root = runs.root / "hm_lgbm_standalone"
    if not (root / "LATEST.json").is_file():
        return nb2_metrics_df
    try:
        run_path, manifest = _load_run(root)
        if (manifest.get("schema_version") != "hm_lgbm_standalone_v1"
                or manifest.get("nb1_run_id") != runs.nb1["run_id"]
                or manifest.get("optional_nb2_compare_run_id") != runs.nb2["run_id"]):
            return nb2_metrics_df
        summary_df = pd.read_csv(safe_path(run_path, manifest["artifacts"]["results_summary.csv"]["path"]))
    except (OSError, KeyError, TypeError, ValueError):
        return nb2_metrics_df

    sub = summary_df[
        summary_df["window"].isin(["V", "T"]) & summary_df["method"].isin(LIGHTGBM_COMPARISON_METHODS)
    ].copy()
    if sub.empty:
        return nb2_metrics_df
    sub["cohort"] = sub["cohort"].replace({"has_history": "warm_history"})
    melted = sub.rename(columns={"method": "model"}).melt(
        id_vars=["window", "model", "cohort", "n_users"],
        value_vars=["map_at_12", "recall_at_12"],
        var_name="metric",
        value_name="value",
    )
    melted["run_id"] = manifest["run_id"]
    cols = [c for c in nb2_metrics_df.columns if c in melted.columns]
    return pd.concat([nb2_metrics_df, melted[cols]], ignore_index=True)


def load_tables(runs: ProjectRuns) -> dict:
    """Load only small summaries and the exported demo subset."""
    nb1 = runs.nb1_run
    nb2 = runs.nb2_run
    demo_base = pd.DataFrame(read_json(runs.nb2_artifact("demo_json")))
    article_lookup = pd.read_parquet(runs.nb2_artifact("article_lookup"))
    nb2_metrics_df = pd.read_csv(runs.nb2_artifact("metrics"))
    return {
        "overview": read_json(nb1 / "overview_metrics.json"),
        "quality": read_json(nb1 / "quality_report.json"),
        "customer_missing": read_json(nb1 / "customers_missing.json"),
        "article_missing": read_json(nb1 / "articles_missing.json"),
        "demo_scope": read_json(nb1 / "demo_scope.json"),
        "management": pd.read_csv(nb1 / "management_checks.csv"),
        "storage": pd.read_csv(nb1 / "storage_stats.csv"),
        "query_medians": pd.read_csv(nb1 / "query_benchmark_medians.csv"),
        "scale": pd.read_csv(nb1 / "scale_benchmarks.csv"),
        "channels": pd.DataFrame(read_json(nb1 / "queries" / "Q6_channel_purchases.json")),
        "groups": pd.DataFrame(read_json(nb1 / "queries" / "Q5_group_purchases.json")),
        "metrics": load_metrics_with_lgbm_cohorts(runs, nb2_metrics_df),
        "scopes": pd.read_csv(runs.nb2_artifact("data_scopes")),
        "bootstrap": pd.read_csv(nb2 / "paired_bootstrap.csv"),
        "trials": pd.read_csv(runs.nb2_artifact("validation_trials")),
        "selection": read_json(runs.nb2_artifact("selection_lock")),
        "demo": demo_base,
        "demo_all": load_demo_all(runs, demo_base, article_lookup),
        "history": pd.read_parquet(runs.nb2_artifact("demo_history")),
        "article_lookup": article_lookup,
    }



METHOD_NAMES = {"als", "popularity", "recent_repeat_popularity", "recent_repeat_als_popularity"}


def model_context(runs: ProjectRuns, window: str = "T") -> dict:
    if window == "F":
        if runs.serving is None:
            raise ValueError("Chưa có mô hình cuối. Chạy Train_Final_HM_Sau_Danh_Gia.ipynb và thêm hm_serving.")
        m = runs.serving
        return {"window": "F", "model_path": safe_path(runs.serving_run, m["models"]["F"]),
                "cutoff": date.fromisoformat(m["prediction_start"]),
                "target_end": date.fromisoformat(m["prediction_end"]),
                "training_rows": m["training_rows"], "run_id": m["run_id"],
                "history_end": m["training_max_date"], "scope": "future_after_dataset"}
    if window not in ("V", "T"):
        raise ValueError("window must be V, T or F")
    prefix = "validation" if window == "V" else "test"
    p = runs.nb2["protocol"]
    cutoff = date.fromisoformat(p[prefix + "_start"])
    return {"window": window, "model_path": safe_path(runs.nb2_run, runs.nb2["models"][window]),
            "cutoff": cutoff, "target_end": date.fromisoformat(p[prefix + "_end"]),
            "training_rows": None, "run_id": runs.nb2["run_id"],
            "history_end": (cutoff - timedelta(days=1)).isoformat(), "scope": "backtest"}


def customer_index(runs: ProjectRuns, customer_id: str) -> int | None:
    found = ds.dataset(runs.nb1_artifact("user_map"), format="parquet").to_table(
        filter=ds.field("customer_id") == customer_id, columns=["user_idx"]).to_pylist()
    if len(found) > 1:
        raise ValueError("Mã khách bị trùng trong mapping NB1.")
    return int(found[0]["user_idx"]) if found else None


@lru_cache(maxsize=3)
def _item_factors(model_path: str):
    table = ds.dataset(Path(model_path) / "itemFactors", format="parquet").to_table(columns=["id", "features"])
    ids = np.asarray(table.column("id").to_numpy(), dtype=np.int32)
    vectors = np.asarray(table.column("features").to_pylist(), dtype=np.float32)
    if vectors.ndim != 2 or len(ids) == 0 or len(np.unique(ids)) != len(ids) or not np.isfinite(vectors).all():
        raise ValueError("Factor sản phẩm không hợp lệ.")
    return ids, vectors


@lru_cache(maxsize=1)
def _item_map(path: str) -> pd.DataFrame:
    frame = pd.read_parquet(path, columns=["item_idx", "article_id"])
    if frame.item_idx.duplicated().any() or frame.article_id.duplicated().any():
        raise ValueError("Mapping sản phẩm không một-một.")
    return frame


def infer_als(runs: ProjectRuns, article_lookup: pd.DataFrame, customer_id: str, window: str,
              exclude_articles: set[str] | None = None) -> pd.DataFrame | None:
    """Compute fresh top-k scores for any mapped, factored user; never fit a model."""
    context = model_context(runs, window)
    idx = customer_index(runs, customer_id)
    if idx is None:
        return None
    factor = ds.dataset(context["model_path"] / "userFactors", format="parquet").to_table(
        filter=ds.field("id") == idx, columns=["features"]).to_pylist()
    if not factor:
        return None
    if len(factor) != 1:
        raise ValueError("Factor khách không duy nhất.")
    ids, vectors = _item_factors(str(context["model_path"]))
    user = np.asarray(factor[0]["features"], dtype=np.float32)
    if user.shape != (vectors.shape[1],) or not np.isfinite(user).all():
        raise ValueError("Factor khách không hợp lệ hoặc sai số chiều.")
    scores = vectors @ user
    if not np.isfinite(scores).all():
        raise ValueError("Điểm ALS không hữu hạn.")
    # Tie-break deterministic by item_idx; near-ties may differ slightly from Spark BLAS.
    order = np.lexsort((ids, -scores))
    ranked = pd.DataFrame({"item_idx": ids[order], "als_score": scores[order]})
    ranked = ranked.merge(_item_map(str(runs.nb1_artifact("item_map"))), on="item_idx", how="left", validate="one_to_one")
    if ranked.article_id.isna().any():
        raise ValueError("ALS item index thiếu trong mapping NB1.")
    if exclude_articles:
        ranked = ranked[~ranked.article_id.isin(exclude_articles)]
    ranked = ranked.head(int(runs.nb2["protocol"]["k"])).copy()
    ranked.insert(0, "rank", np.arange(1, len(ranked) + 1))
    return ranked.merge(article_lookup, on="article_id", how="left", validate="one_to_one").reset_index(drop=True)


def customer_history(runs: ProjectRuns, customer_id: str, window: str = "T") -> pd.DataFrame:
    """Read a customer's complete available history strictly before the model cutoff."""
    context = model_context(runs, window)
    dataset = ds.dataset(runs.nb1_artifact("transactions"), format="parquet", partitioning="hive")
    expr = ((ds.field("customer_id") == customer_id) &
            (ds.field("t_dat") < pa.scalar(context["cutoff"], type=pa.date32())))
    columns = [c for c in ["customer_id", "article_id", "t_dat", "sales_channel_id"] if c in dataset.schema.names]
    scanner = dataset.scanner(filter=expr, columns=columns, batch_size=8192)
    batches, n = [], 0
    for batch in scanner.to_batches():
        n += batch.num_rows
        if n > 100000:
            raise ValueError("Khách có trên 100.000 dòng; cần tăng giới hạn xem lịch sử có chủ đích.")
        if batch.num_rows:
            batches.append(batch)
    if not batches:
        return pd.DataFrame(columns=columns)
    h = pa.Table.from_batches(batches).to_pandas()
    h["t_dat"] = pd.to_datetime(h["t_dat"])
    return h.sort_values(["t_dat", "article_id"], ascending=[False, True]).reset_index(drop=True)


@lru_cache(maxsize=3)
def _popularity(path: str, cutoff_iso: str, weeks: int) -> tuple[str, ...]:
    cutoff = date.fromisoformat(cutoff_iso)
    dataset = ds.dataset(path, format="parquet", partitioning="hive")
    expr = ((ds.field("t_dat") >= pa.scalar(cutoff - timedelta(weeks=weeks), type=pa.date32())) &
            (ds.field("t_dat") < pa.scalar(cutoff, type=pa.date32())))
    counts = {}
    for batch in dataset.scanner(filter=expr, columns=["article_id"], batch_size=65536).to_batches():
        for key, count in batch.column(0).to_pandas().value_counts().items():
            counts[key] = counts.get(key, 0) + int(count)
    return tuple(sorted(counts, key=lambda key: (-counts[key], key)))


def predict_customer(runs: ProjectRuns, article_lookup: pd.DataFrame, customer_id: str,
                     window: str = "T", method: str = "recent_repeat_als_popularity", exclude_seen: bool = False) -> dict:
    customer_id = customer_id.strip()
    if not customer_id or customer_index(runs, customer_id) is None:
        raise ValueError("Không tìm thấy mã khách trong danh mục NB1. Dán đầy đủ customer_id của bộ dữ liệu.")
    if method not in METHOD_NAMES:
        raise ValueError("Phương pháp chưa được hỗ trợ.")
    ctx = model_context(runs, window)
    history = customer_history(runs, customer_id, window)
    seen = set(history.article_id) if not history.empty else set()
    excluded = seen if exclude_seen else set()
    k = int(runs.nb2["protocol"]["k"])
    primary = []
    als = None
    if method in {"als", "recent_repeat_als_popularity"}:
        als = infer_als(runs, article_lookup, customer_id, window, excluded)
    if method in {"recent_repeat_popularity", "recent_repeat_als_popularity"} and not history.empty:
        recent = history[history.t_dat >= pd.Timestamp(ctx["cutoff"] - timedelta(weeks=int(runs.nb2["protocol"]["repeat_weeks"])))]
        repeated = recent.groupby("article_id", as_index=False).agg(last_purchase=("t_dat", "max"), purchase_count=("t_dat", "size"))
        repeated = repeated.sort_values(["last_purchase", "purchase_count", "article_id"], ascending=[False, False, True])
        primary += [(r.article_id, None, "recent_repeat") for r in repeated.itertuples() if r.article_id not in excluded][:k]
    if als is not None:
        primary += [(r.article_id, float(r.als_score), "als") for r in als.itertuples()]
    pop = _popularity(str(runs.nb1_artifact("transactions")), ctx["cutoff"].isoformat(), int(runs.nb2["protocol"]["popularity_weeks"]))
    fill_source = "popularity" if method == "popularity" else "popularity_fill"
    candidates = primary + [(a, None, fill_source) for a in pop]
    unique, rows = set(), []
    for article, score, source in candidates:
        if article in excluded or article in unique:
            continue
        unique.add(article)
        rows.append({"rank": len(rows) + 1, "article_id": article, "als_score": score, "source": source})
        if len(rows) == k:
            break
    if len(rows) != k:
        raise ValueError("Không đủ 12 sản phẩm hợp lệ sau khi áp dụng lựa chọn hiện tại.")
    recs = pd.DataFrame(rows).merge(article_lookup, on="article_id", how="left", validate="one_to_one")
    recs["purchased_before"] = recs.article_id.isin(seen)
    recs.insert(0, "customer_id", customer_id)
    recs["model_run_id"] = ctx["run_id"]
    recs["target_start"] = ctx["cutoff"].isoformat()
    recs["target_end"] = ctx["target_end"].isoformat()
    recs["method"] = method
    recs["exclude_seen"] = exclude_seen
    return {"recommendations": recs, "history": history, "context": ctx,
            "has_factor": als is not None, "customer_id": customer_id,
            "method": method, "exclude_seen": exclude_seen}
