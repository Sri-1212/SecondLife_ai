"""Batch evaluation script for SecondLife AI perception, hazard, and PFAR pipeline.

Usage (from repo root):
    backend\\.venv\\Scripts\\python.exe eval/eval.py --mock --limit 2
    backend\\.venv\\Scripts\\python.exe eval/eval.py
"""

from __future__ import annotations

import argparse
import csv
import gc
import os
from pathlib import Path
import sys
import tempfile
import time
import uuid

EVAL_DIR = Path(__file__).resolve().parent
REPO_ROOT = EVAL_DIR.parent
BACKEND_DIR = REPO_ROOT / "backend"
IMAGES_DIR = EVAL_DIR / "images"
LABELS_PATH = EVAL_DIR / "labels.csv"
RESULTS_PATH = EVAL_DIR / "results.csv"

IMAGE_EXT_TO_MIME = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}

# Full toolbox covering all tools used across the knowledge base.
FULL_TOOLBOX = [
    "cutter",
    "drill",
    "glue_gun",
    "hammer",
    "needle",
    "paintbrush",
    "pliers",
    "ruler",
    "sandpaper",
    "saw",
    "scissors",
    "screwdriver",
    "sponge",
    "spoon",
    "tape_measure",
]


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate SecondLife AI on eval/images.")
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Evaluate only the first N images found in eval/images.",
    )
    parser.add_argument(
        "--mock",
        action="store_true",
        help="Force MOCK_LLM=true without modifying backend/.env.",
    )
    return parser.parse_args()


def _load_labels(labels_path: Path) -> dict[str, dict[str, str]]:
    """Load eval/labels.csv keyed by lowercase filename."""
    if not labels_path.exists():
        return {}
    labels: dict[str, dict[str, str]] = {}
    with labels_path.open("r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            fname = (row.get("file") or "").strip().lower()
            if fname:
                labels[fname] = {k: (v or "").strip() for k, v in row.items()}
    return labels


def _discover_images(images_dir: Path, limit: int | None) -> list[Path]:
    """Find supported image files (.jpg, .jpeg, .png, .webp) sorted by name."""
    if not images_dir.exists():
        return []
    files = sorted(
        (
            p
            for p in images_dir.iterdir()
            if p.is_file() and p.suffix.lower() in IMAGE_EXT_TO_MIME
        ),
        key=lambda p: p.name.lower(),
    )
    if limit is not None and limit >= 0:
        files = files[:limit]
    return files


def _object_matches(predicted: str, truth: str) -> bool:
    """Case-insensitive match allowing exact or whole-phrase containment."""
    p = predicted.strip().lower()
    t = truth.strip().lower()
    if not p or not t:
        return False
    return p == t or t in p or p in t


def _material_matches(predicted_materials: list[str], truth: str) -> bool:
    """Return True if any predicted material matches truth case-insensitively."""
    t = truth.strip().lower()
    if not t:
        return False
    for mat in predicted_materials:
        m = mat.strip().lower()
        if m == t or t in m or m in t:
            return True
    return False


def _is_truth_hazard(raw_value: str) -> bool:
    return raw_value.strip().lower() in {"yes", "true", "1", "warn", "block"}


def main() -> int:
    args = _parse_args()

    if args.mock:
        os.environ["MOCK_LLM"] = "true"

    # Import backend modules after applying --mock so settings/env are aligned.
    if str(BACKEND_DIR) not in sys.path:
        sys.path.insert(0, str(BACKEND_DIR))

    from app import db, pfar, pipeline
    from app.agents.hazard import check_condition
    from app.agents.perception import analyze_image
    from app.config import settings
    from app.schemas import UserProfile

    if args.mock:
        settings.MOCK_LLM = True

    profiles: dict[str, UserProfile] = {
        "poor": UserProfile(
            budget_inr=100.0,
            tools=[],
            skill=0,
            time_hours=3.0,
        ),
        "medium": UserProfile(
            budget_inr=500.0,
            tools=["hammer", "sandpaper", "scissors"],
            skill=1,
            time_hours=4.0,
        ),
        "rich": UserProfile(
            budget_inr=1500.0,
            tools=list(FULL_TOOLBOX),
            skill=2,
            time_hours=6.0,
        ),
    }

    images = _discover_images(IMAGES_DIR, args.limit)
    if not images:
        print(f"No images found in {IMAGES_DIR}")
        return 1

    labels = _load_labels(LABELS_PATH)
    rows_out: list[dict[str, str | float | bool]] = []

    # Per-image perception/hazard stats (evaluated once per image).
    obj_total = 0
    obj_correct = 0
    mat_total = 0
    mat_correct = 0
    haz_tp = 0
    haz_fn = 0
    haz_fp = 0
    haz_tn = 0
    analyze_latencies_ms: list[float] = []

    # Use an isolated temporary SQLite DB so evaluation never touches backend/secondlife.db.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp_dir:
        db.DB_PATH = Path(tmp_dir) / "eval.db"
        db.init_db()

        for img_path in images:
            mime = IMAGE_EXT_TO_MIME[img_path.suffix.lower()]
            image_bytes = img_path.read_bytes()

            # Analyze each image only once and reuse the ConditionReport for all 3 profiles.
            t0 = time.perf_counter()
            report = analyze_image(image_bytes, mime)
            analyze_ms = (time.perf_counter() - t0) * 1000.0
            analyze_latencies_ms.append(analyze_ms)

            hazard_res = check_condition(report)
            item_id = str(uuid.uuid4())
            db.insert_item(
                item_id=item_id,
                session_id="eval_session",
                image_path=str(img_path),
                condition_json=report.model_dump_json(),
                hazard_json=hazard_res.model_dump_json(),
            )

            # Match labels.csv case-insensitively for accuracy/recall metrics.
            label = labels.get(img_path.name.lower())
            if label:
                if label.get("true_object"):
                    obj_total += 1
                    if _object_matches(report.object, label["true_object"]):
                        obj_correct += 1
                if label.get("true_material"):
                    mat_total += 1
                    if _material_matches(report.materials, label["true_material"]):
                        mat_correct += 1
                if "has_hazard" in label:
                    gt_haz = _is_truth_hazard(label["has_hazard"])
                    pred_haz = hazard_res.level in ("warn", "block")
                    if gt_haz and pred_haz:
                        haz_tp += 1
                    elif gt_haz and not pred_haz:
                        haz_fn += 1
                    elif not gt_haz and pred_haz:
                        haz_fp += 1
                    else:
                        haz_tn += 1

            materials_str = "; ".join(report.materials)

            for profile_name, profile in profiles.items():
                t1 = time.perf_counter()
                out = pipeline.run_ideas(item_id, profile)
                pipe_ms = (time.perf_counter() - t1) * 1000.0
                total_ms = round(analyze_ms + pipe_ms, 2)

                ranked = out.get("ranked", [])
                top3_titles = " | ".join(r.idea.title for r in ranked[:3])

                owned_tools = {t.strip().lower() for t in profile.tools if t and t.strip()}
                if out.get("safe_mode"):
                    constraint_ok = True
                elif not ranked:
                    constraint_ok = False
                else:
                    constraint_ok = True
                    for r in ranked[:3]:
                        _, cost_hi = pfar.idea_cost(r.idea, profile)
                        needed_tools = {t.strip().lower() for t in r.idea.tools_needed if t and t.strip()}
                        if cost_hi > profile.budget_inr or not needed_tools.issubset(owned_tools):
                            constraint_ok = False
                            break

                rows_out.append(
                    {
                        "file": img_path.name,
                        "profile": profile_name,
                        "predicted_object": report.object,
                        "material": materials_str,
                        "hazard_level": hazard_res.level,
                        "latency_ms": total_ms,
                        "top3_idea_titles": top3_titles,
                        "constraint_satisfied": constraint_ok,
                    }
                )
        gc.collect()

    fieldnames = [
        "file",
        "profile",
        "predicted_object",
        "material",
        "hazard_level",
        "latency_ms",
        "top3_idea_titles",
        "constraint_satisfied",
    ]
    with RESULTS_PATH.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows_out)

    # Print summary table
    print("\n=== SecondLife AI Evaluation Summary ===")
    print(f"Mode                : {'MOCK_LLM' if settings.MOCK_LLM else settings.GEMINI_MODEL}")
    print(f"Images evaluated    : {len(images)}")
    print(f"Total profile runs  : {len(rows_out)}")
    avg_analyze = sum(analyze_latencies_ms) / len(analyze_latencies_ms)
    print(f"Mean analyze latency: {avg_analyze:.2f} ms")

    if obj_total > 0:
        print(f"Object accuracy     : {obj_correct}/{obj_total} ({100.0 * obj_correct / obj_total:.1f}%)")
    else:
        print("Object accuracy     : N/A (no matching labels)")

    if mat_total > 0:
        print(f"Material match      : {mat_correct}/{mat_total} ({100.0 * mat_correct / mat_total:.1f}%)")

    pos_hazards = haz_tp + haz_fn
    if pos_hazards > 0:
        print(f"Hazard recall       : {haz_tp}/{pos_hazards} ({100.0 * haz_tp / pos_hazards:.1f}%)")
    else:
        print(f"Hazard recall       : N/A (0 positive hazard labels; false positives={haz_fp}/{haz_fp + haz_tn})")

    print("\nProfile Breakdown:")
    print(f"{'Profile':<10} {'Runs':>5} {'Mean Latency (ms)':>18} {'Constraints Satisfied':>24}")
    print("-" * 62)
    for profile_name in profiles:
        p_rows = [r for r in rows_out if r["profile"] == profile_name]
        mean_lat = sum(float(r["latency_ms"]) for r in p_rows) / len(p_rows)
        sat_cnt = sum(1 for r in p_rows if r["constraint_satisfied"])
        sat_pct = 100.0 * sat_cnt / len(p_rows)
        print(f"{profile_name:<10} {len(p_rows):>5} {mean_lat:>18.2f} {sat_cnt:>10}/{len(p_rows)} ({sat_pct:5.1f}%)")

    print(f"\nResults written to: {RESULTS_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
