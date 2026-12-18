#!/usr/bin/env python3
"""Build the four-class flyingsword gesture-landmark dataset from HaGRIDv2.

The output is a small, balanced, landmark-only subset. Only the official
HaGRIDv2 annotation JSON files are read; images are never downloaded or stored.

Example:
    python scripts/build_hagrid_gesture_dataset.py \
        --out data/hagridv2_gestures \
        --train-per-class 2000 --val-per-class 400 --test-per-class 400

By default the annotations are read straight out of the official ZIP over HTTP
Range requests, so only the ~170 MB of relevant class JSON files are fetched
(the full annotation archive is ~686 MB). Pass --zip-path to use a local copy
of annotations.zip instead.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import random
import sys
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

try:  # requests is only needed for the remote-ZIP mode
    import requests
except ImportError:  # pragma: no cover - handled at runtime
    requests = None  # type: ignore[assignment]


SOURCE_ZIP_URL = (
    "https://rndml-team-cv.obs.ru-moscow-1.hc.sbercloud.ru/datasets/"
    "hagrid_v2/annotations_with_landmarks/annotations.zip"
)
SOURCE_REPO = "https://github.com/hukenovs/hagrid"
SOURCE_LICENSE_URL = (
    "https://github.com/hukenovs/hagrid/blob/master/license/en_us.pdf"
)

SPLITS = ("train", "val", "test")

# Project label -> source labels in HaGRIDv2.
# All source labels in a group describe the same hand pose:
#   sword: index + middle finger extended (V sign), fingers apart/together,
#          upright/inverted
#   palm:  open palm, fingers spread/together, upright/inverted
#   fist:  closed fist
#   rock:  index + pinky finger extended (rock sign, used as "结印" in the game)
TARGET_LABELS: dict[str, dict[str, Any]] = {
    "sword": {
        "zh": "剑指",
        "description": "食指与中指伸展（V 手势）",
        "source_labels": ["peace", "peace_inverted", "two_up", "two_up_inverted"],
    },
    "fist": {
        "zh": "握拳",
        "description": "四指握拳",
        "source_labels": ["fist"],
    },
    "palm": {
        "zh": "张掌",
        "description": "张开手掌",
        "source_labels": ["palm", "stop", "stop_inverted"],
    },
    "rock": {
        "zh": "结印",
        "description": "食指与小指伸展（rock sign）",
        "source_labels": ["rock"],
    },
}
TARGET_ORDER = ("sword", "fist", "palm", "rock")
CANONICAL_PREVIEW_SOURCE = {
    "sword": "peace",
    "fist": "fist",
    "palm": "palm",
    "rock": "rock",
}

# MediaPipe hand landmark order (0 = wrist, 4 = thumb tip, ...).
HAND_LANDMARK_NAMES = [
    "wrist",
    "thumb_cmc",
    "thumb_mcp",
    "thumb_ip",
    "thumb_tip",
    "index_mcp",
    "index_pip",
    "index_dip",
    "index_tip",
    "middle_mcp",
    "middle_pip",
    "middle_dip",
    "middle_tip",
    "ring_mcp",
    "ring_pip",
    "ring_dip",
    "ring_tip",
    "pinky_mcp",
    "pinky_pip",
    "pinky_dip",
    "pinky_tip",
]

HAND_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20),
    (0, 17),
]


def log(message: str) -> None:
    print(message, flush=True)


class HttpRangeFile(io.RawIOBase):
    """Minimal seekable file-like object backed by HTTP Range requests."""

    def __init__(
        self,
        url: str,
        *,
        timeout: tuple[float, float] = (15, 180),
        retries: int = 7,
    ) -> None:
        if requests is None:
            raise SystemExit(
                "This script needs the 'requests' package for remote ZIP reads. "
                "Install it with: pip install requests"
            )
        self.url = url
        self._timeout = timeout
        self._retries = retries
        self._session = requests.Session()
        self._session.headers.update(
            {
                "User-Agent": "flyingsword-dataset-builder/1.0",
                "Accept-Encoding": "identity",
            }
        )
        self._pos = 0
        self._size: int | None = None

    # io.RawIOBase compatibility -----------------------------------------
    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def tell(self) -> int:
        return self._pos

    @property
    def size(self) -> int:
        if self._size is None:
            last: str | None = None
            for attempt in range(self._retries):
                try:
                    response = self._session.head(
                        self.url, timeout=self._timeout, allow_redirects=True
                    )
                    if response.status_code == 200:
                        self._size = int(response.headers["content-length"])
                        break
                    if response.status_code == 206:
                        self._size = int(
                            response.headers["content-range"].rsplit("/", 1)[-1]
                        )
                        break
                    last = f"HTTP {response.status_code}"
                except Exception as exc:  # network errors
                    last = f"{type(exc).__name__}: {exc}"
                wait = min(2**attempt, 20)
                log(f"  [HEAD retry {attempt + 1}/{self._retries}] {last}; sleep {wait}s")
                time.sleep(wait)
            if self._size is None:
                raise RuntimeError(f"Could not determine ZIP size: {last}")
        return self._size

    def seek(self, offset: int, whence: int = io.SEEK_SET) -> int:
        if whence == io.SEEK_SET:
            new_pos = offset
        elif whence == io.SEEK_CUR:
            new_pos = self._pos + offset
        elif whence == io.SEEK_END:
            new_pos = self.size + offset
        else:
            raise ValueError(f"invalid whence: {whence}")
        if new_pos < 0:
            raise ValueError("negative seek position")
        self._pos = new_pos
        return new_pos

    def _read_range(self, start: int, end: int) -> bytes:
        last: str | None = None
        for attempt in range(self._retries):
            try:
                response = self._session.get(
                    self.url,
                    headers={"Range": f"bytes={start}-{end}"},
                    timeout=self._timeout,
                )
                if response.status_code == 206:
                    data = response.content
                    expected = end - start + 1
                    if len(data) != expected:
                        raise RuntimeError(
                            f"short range response: got {len(data)}, expected {expected}"
                        )
                    return data
                if response.status_code == 200:
                    # The server ignored Range. Avoid downloading a 686 MB file
                    # accidentally when only a small footer was requested.
                    raise RuntimeError("server ignored the Range header")
                last = f"HTTP {response.status_code}"
            except Exception as exc:
                last = f"{type(exc).__name__}: {exc}"
            wait = min(2**attempt, 20)
            log(f"  [range retry {attempt + 1}/{self._retries}] {last}; sleep {wait}s")
            time.sleep(wait)
        raise RuntimeError(f"Failed to read bytes {start}-{end}: {last}")

    def read(self, size: int = -1) -> bytes:
        if size is None or size < 0:
            size = self.size - self._pos
        if size == 0:
            return b""
        end = min(self._pos + size, self.size) - 1
        if end < self._pos:
            return b""
        data = self._read_range(self._pos, end)
        self._pos += len(data)
        return data

    def readinto(self, buffer: bytearray | memoryview) -> int:
        data = self.read(len(buffer))
        buffer[: len(data)] = data
        return len(data)


def valid_landmarks(
    record: dict[str, Any],
    source_label: str,
    *,
    coord_margin: float,
    min_palm_size: float,
) -> list[tuple[float, float]] | None:
    """Return one valid 21x2 hand, or None if this record is not suitable.

    We keep only images with exactly one hand and exactly one label, which
    removes ambiguous multi-hand frames. Coordinates are normalized image
    coordinates as distributed by HaGRIDv2.
    """
    if record.get("labels") != [source_label]:
        return None

    hands = record.get("hand_landmarks")
    if not isinstance(hands, list) or len(hands) != 1:
        return None
    points = hands[0]
    if not isinstance(points, list) or len(points) != 21:
        return None

    cleaned: list[tuple[float, float]] = []
    for point in points:
        if not isinstance(point, (list, tuple)) or len(point) < 2:
            return None
        try:
            x = float(point[0])
            y = float(point[1])
        except (TypeError, ValueError):
            return None
        if not (math.isfinite(x) and math.isfinite(y)):
            return None
        if not (-coord_margin <= x <= 1 + coord_margin):
            return None
        if not (-coord_margin <= y <= 1 + coord_margin):
            return None
        cleaned.append((x, y))

    # Reject collapsed/invalid hand skeletons.
    palm_dx = cleaned[9][0] - cleaned[0][0]
    palm_dy = cleaned[9][1] - cleaned[0][1]
    if math.hypot(palm_dx, palm_dy) < min_palm_size:
        return None
    return cleaned


def read_source_pool(
    zip_file: zipfile.ZipFile,
    split: str,
    source_label: str,
    *,
    cache_dir: Path | None,
    coord_margin: float,
    min_palm_size: float,
) -> list[dict[str, Any]]:
    entry_name = f"annotations/{split}/{source_label}.json"
    json_path = cache_dir / split / f"{source_label}.json" if cache_dir else None

    if json_path and json_path.exists():
        log(f"  {entry_name}: using cache {json_path}")
        records = json.loads(json_path.read_text(encoding="utf-8"))
    else:
        log(f"  {entry_name}: reading from ZIP ...")
        started = time.time()
        raw = zip_file.read(entry_name)
        if json_path:
            json_path.parent.mkdir(parents=True, exist_ok=True)
            json_path.write_bytes(raw)
        records = json.loads(raw)
        log(
            f"  {entry_name}: {len(records)} images "
            f"({len(raw) / 1_000_000:.1f} MB JSON, {time.time() - started:.1f}s)"
        )

    pool: list[dict[str, Any]] = []
    for image_id, record in records.items():
        landmarks = valid_landmarks(
            record,
            source_label,
            coord_margin=coord_margin,
            min_palm_size=min_palm_size,
        )
        if landmarks is None:
            continue
        pool.append(
            {
                "image_id": image_id,
                "source_label": source_label,
                "user_id": record.get("user_id"),
                "landmarks": landmarks,
            }
        )
    log(f"  {entry_name}: {len(pool)} single-hand valid landmarks")
    return pool


def split_quotas(total: int, count: int) -> list[int]:
    base, remainder = divmod(total, count)
    return [base + (1 if index < remainder else 0) for index in range(count)]


def sample_source(
    pool: list[dict[str, Any]],
    quota: int,
    rng_seed: str,
) -> list[dict[str, Any]]:
    if len(pool) < quota:
        raise RuntimeError(
            f"Not enough valid samples in a source label: need {quota}, "
            f"got {len(pool)}. Lower --*-per-class or extend the label mapping."
        )
    ordered = sorted(pool, key=lambda item: item["image_id"])
    random.Random(rng_seed).shuffle(ordered)
    return ordered[:quota]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def make_preview(
    samples: Iterable[dict[str, Any]], output_path: Path
) -> None:
    """Render a 4x4 skeleton preview (one row per class)."""
    try:
        import matplotlib.pyplot as plt
        import numpy as np
    except ImportError:
        log("matplotlib is not installed; skipping preview image (use --no-preview to silence).")
        return

    colors = {
        "sword": "#34f5a8",
        "fist": "#7dd3fc",
        "palm": "#fbbf24",
        "rock": "#f472b6",
    }
    samples_by_label: dict[str, list[dict[str, Any]]] = {label: [] for label in TARGET_ORDER}
    for sample in samples:
        samples_by_label[sample["label"]].append(sample)

    fig, axes = plt.subplots(
        len(TARGET_ORDER),
        4,
        figsize=(10.5, 9.6),
        facecolor="#0b1220",
    )
    for row, label in enumerate(TARGET_ORDER):
        candidates = samples_by_label[label]
        canonical = CANONICAL_PREVIEW_SOURCE[label]
        preferred = [s for s in candidates if s["source_label"] == canonical]
        display = (preferred or candidates)[:4]

        for col in range(4):
            axis = axes[row][col]
            axis.set_facecolor("#0b1220")
            axis.set_xticks([])
            axis.set_yticks([])
            for spine in axis.spines.values():
                spine.set_visible(False)

            if col >= len(display):
                continue
            points = np.asarray(display[col]["landmarks"], dtype=np.float64)
            # Translate to the wrist, scale by palm size, and rotate the
            # wrist->middle-MCP axis to point "up" in the plot.
            wrist = points[0]
            palm = points[9] - wrist
            scale = float(np.linalg.norm(palm)) or 1.0
            angle = math.atan2(palm[1], palm[0])
            delta = -math.pi / 2 - angle
            rotation = np.array(
                [
                    [math.cos(delta), -math.sin(delta)],
                    [math.sin(delta), math.cos(delta)],
                ]
            )
            normalized = (points - wrist) @ rotation.T / scale
            display_points = np.column_stack(
                [normalized[:, 0], -normalized[:, 1]]
            )

            for a, b in HAND_CONNECTIONS:
                axis.plot(
                    [display_points[a, 0], display_points[b, 0]],
                    [display_points[a, 1], display_points[b, 1]],
                    color=colors[label],
                    linewidth=2.2,
                    alpha=0.95,
                    solid_capstyle="round",
                )
            axis.scatter(
                display_points[:, 0],
                display_points[:, 1],
                s=12,
                color="#e7f9ff",
                zorder=3,
            )
            axis.set_xlim(-0.95, 0.95)
            axis.set_ylim(-0.35, 2.45)
            axis.set_aspect("equal", adjustable="box")
            axis.set_title(
                f"{label} #{col + 1}",
                color="#9fb6c6",
                fontsize=9,
                pad=2,
            )

        axes[row][0].set_ylabel(
            label,
            color=colors[label],
            fontsize=14,
            fontweight="bold",
            labelpad=18,
        )

    fig.suptitle(
        "HaGRIDv2 hand landmarks · 4 target gestures (normalized for display)",
        color="#e7f9ff",
        fontsize=15,
        y=0.995,
    )
    fig.text(
        0.5,
        0.006,
        "Source: HaGRIDv2 annotations (MediaPipe 21-point landmarks); "
        "this subset redistributes landmarks only.",
        ha="center",
        color="#7f9dad",
        fontsize=8.5,
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, dpi=150, facecolor=fig.get_facecolor(), bbox_inches="tight")
    plt.close(fig)
    log(f"Wrote preview: {output_path}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("data/hagridv2_gestures"),
        help="Output directory.",
    )
    parser.add_argument(
        "--zip-url",
        default=SOURCE_ZIP_URL,
        help="URL of the official HaGRIDv2 annotations_with_landmarks ZIP.",
    )
    parser.add_argument(
        "--zip-path",
        type=Path,
        default=None,
        help="Use an already downloaded annotations.zip instead of HTTP Range reads.",
    )
    parser.add_argument("--train-per-class", type=int, default=2000)
    parser.add_argument("--val-per-class", type=int, default=400)
    parser.add_argument("--test-per-class", type=int, default=400)
    parser.add_argument("--seed", type=int, default=20261217)
    parser.add_argument(
        "--coord-margin",
        type=float,
        default=0.05,
        help="Allowed margin outside [0, 1] for normalized x/y coordinates.",
    )
    parser.add_argument(
        "--min-palm-size",
        type=float,
        default=0.01,
        help="Minimum wrist-middle_mcp distance in normalized coordinates.",
    )
    parser.add_argument(
        "--cache-dir",
        type=Path,
        default=None,
        help="Optional directory for caching decompressed annotation JSON files.",
    )
    parser.add_argument(
        "--no-preview",
        action="store_true",
        help="Skip rendering preview/landmarks_by_class.png (matplotlib).",
    )
    args = parser.parse_args()

    if min(args.train_per_class, args.val_per_class, args.test_per_class) < 0:
        parser.error("per-class counts must be non-negative")

    per_split_counts = {
        "train": args.train_per_class,
        "val": args.val_per_class,
        "test": args.test_per_class,
    }

    args.out.mkdir(parents=True, exist_ok=True)
    zip_file: zipfile.ZipFile | None = None
    remote_file: HttpRangeFile | None = None
    try:
        if args.zip_path:
            log(f"Opening local ZIP: {args.zip_path}")
            zip_file = zipfile.ZipFile(args.zip_path)
        else:
            log(f"Opening remote ZIP (HTTP Range): {args.zip_url}")
            remote_file = HttpRangeFile(args.zip_url)
            zip_file = zipfile.ZipFile(
                io.BufferedReader(remote_file, buffer_size=1024 * 1024)
            )

        all_samples: list[dict[str, Any]] = []
        split_stats: dict[str, Any] = {}
        files_written: dict[str, Any] = {}
        seen_image_ids: set[str] = set()

        for split in SPLITS:
            per_class = per_split_counts[split]
            log(f"\n=== {split}: {per_class} samples per class ===")
            split_samples: list[dict[str, Any]] = []
            class_stats: dict[str, Any] = {}
            source_counts: dict[str, int] = {}

            for target_label in TARGET_ORDER:
                source_labels = TARGET_LABELS[target_label]["source_labels"]
                quotas = split_quotas(per_class, len(source_labels))
                chosen: list[dict[str, Any]] = []

                for source_label, quota in zip(source_labels, quotas):
                    if quota == 0:
                        continue
                    pool = read_source_pool(
                        zip_file,
                        split,
                        source_label,
                        cache_dir=args.cache_dir,
                        coord_margin=args.coord_margin,
                        min_palm_size=args.min_palm_size,
                    )
                    picked = sample_source(
                        pool,
                        quota,
                        f"{args.seed}|{split}|{target_label}|{source_label}",
                    )
                    for sample in picked:
                        sample["label"] = target_label
                        sample["split"] = split
                    chosen.extend(picked)
                    source_counts[source_label] = source_counts.get(source_label, 0) + len(picked)

                if len(chosen) < per_class:
                    raise RuntimeError(
                        f"{split}/{target_label}: only {len(chosen)} samples, "
                        f"expected {per_class}"
                    )

                # Deterministic mixed order so partial epochs do not read only
                # one source variant (e.g. only 'peace' for 'sword').
                random.Random(f"{args.seed}|{split}|{target_label}|final").shuffle(chosen)
                for index, sample in enumerate(chosen):
                    sample["id"] = f"{split}_{target_label}_{index:05d}"
                    duplicate = sample["image_id"] in seen_image_ids
                    if duplicate:
                        raise RuntimeError(
                            f"Duplicate image_id in selected split: {sample['image_id']}"
                        )
                    seen_image_ids.add(sample["image_id"])
                split_samples.extend(chosen)
                class_stats[target_label] = {
                    "count": len(chosen),
                    "source_labels": {
                        source: sum(1 for s in chosen if s["source_label"] == source)
                        for source in source_labels
                    },
                }

            split_samples.sort(key=lambda item: (TARGET_ORDER.index(item["label"]), item["id"]))
            output_path = args.out / f"{split}.jsonl"
            with output_path.open("w", encoding="utf-8", newline="\n") as handle:
                for sample in split_samples:
                    record = {
                        "id": sample["id"],
                        "split": split,
                        "label": sample["label"],
                        "source_label": sample["source_label"],
                        "image_id": sample["image_id"],
                        "user_id": sample["user_id"],
                        "landmarks": [
                            [round(x, 6), round(y, 6)]
                            for x, y in sample["landmarks"]
                        ],
                    }
                    handle.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")))
                    handle.write("\n")

            user_ids = {
                sample["user_id"]
                for sample in split_samples
                if isinstance(sample.get("user_id"), str) and sample["user_id"]
            }
            split_stats[split] = {
                "per_class": {label: class_stats[label]["count"] for label in TARGET_ORDER},
                "total": len(split_samples),
                "source_label_counts": source_counts,
                "class_source_labels": {
                    label: class_stats[label]["source_labels"] for label in TARGET_ORDER
                },
                "unique_users": len(user_ids),
                "unique_images": len({sample["image_id"] for sample in split_samples}),
                "users": user_ids,
                "image_ids": {sample["image_id"] for sample in split_samples},
            }
            files_written[split] = {
                "file": output_path.name,
                "lines": len(split_samples),
                "bytes": output_path.stat().st_size,
                "sha256": sha256_file(output_path),
            }
            all_samples.extend(split_samples)
            log(f"Wrote {output_path}: {len(split_samples)} samples, {output_path.stat().st_size} bytes")

        # ----- integrity checks ------------------------------------------
        log("\nValidating dataset integrity ...")
        user_sets = {
            split: split_stats[split]["users"] for split in SPLITS
        }
        overlap = {}
        for i, first in enumerate(SPLITS):
            for second in SPLITS[i + 1 :]:
                key = f"{first}_vs_{second}"
                overlap[key] = len(user_sets[first] & user_sets[second])
                if overlap[key]:
                    raise RuntimeError(
                        f"Subject leak: {overlap[key]} user_id values overlap between {first} and {second}"
                    )
        if len(seen_image_ids) != len(all_samples):
            raise RuntimeError("Duplicate image_id detected across splits")

        for split in SPLITS:
            expected = per_split_counts[split] * len(TARGET_ORDER)
            if len(split_stats[split]["image_ids"]) != expected == split_stats[split]["total"]:
                raise RuntimeError(f"Unexpected sample count in {split}")
            for label, count in split_stats[split]["per_class"].items():
                if count != per_split_counts[split]:
                    raise RuntimeError(f"Class balance failure: {split}/{label}={count}")

        # Re-read one line and check the serialized shape.
        with (args.out / "train.jsonl").open(encoding="utf-8") as handle:
            first_record = json.loads(handle.readline())
        if len(first_record["landmarks"]) != 21 or any(len(p) != 2 for p in first_record["landmarks"]):
            raise RuntimeError("Serialized landmark shape check failed")
        log("Integrity checks passed (labels balanced, subject-disjoint splits, 21x2 landmarks).")

        # ----- preview ---------------------------------------------------
        if not args.no_preview:
            make_preview(all_samples, args.out / "preview" / "landmarks_by_class.png")

        # ----- manifest --------------------------------------------------
        manifest = {
            "name": "flyingsword-haGRIDv2-4gesture-landmarks",
            "version": "1.0.0",
            "description": (
                "Balanced, landmark-only subset of HaGRIDv2 for the four "
                "flyingsword formations: sword (剑指), fist (握拳), palm (张掌), "
                "rock (结印)."
            ),
            "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "labels": {
                label: {
                    "zh": TARGET_LABELS[label]["zh"],
                    "description": TARGET_LABELS[label]["description"],
                    "source_labels": TARGET_LABELS[label]["source_labels"],
                }
                for label in TARGET_ORDER
            },
            "label_order": list(TARGET_ORDER),
            "landmarks": {
                "count": 21,
                "dimensions": 2,
                "order": HAND_LANDMARK_NAMES,
                "coordinate_system": (
                    "MediaPipe normalized image coordinates: x,y in [0,1], "
                    "origin at the top-left of the original HaGRID image, y down. "
                    "Landmarks are NOT wrist-centered or scale-normalized."
                ),
                "notes": (
                    "Each sample is a single static frame (one HaGRIDv2 image). "
                    "No z coordinate, handedness, image, bbox, or demographic "
                    "metadata is included."
                ),
            },
            "splits": {
                split: {
                    "file": f"{split}.jsonl",
                    "samples": split_stats[split]["total"],
                    "per_class": split_stats[split]["per_class"],
                    "source_labels_per_class": split_stats[split]["class_source_labels"],
                    "source_label_totals": split_stats[split]["source_label_counts"],
                    "unique_users": split_stats[split]["unique_users"],
                    "unique_images": split_stats[split]["unique_images"],
                    "sha256": files_written[split]["sha256"],
                    "bytes": files_written[split]["bytes"],
                }
                for split in SPLITS
            },
            "totals": {
                "samples": len(all_samples),
                "per_class": {
                    label: sum(split_stats[split]["per_class"][label] for split in SPLITS)
                    for label in TARGET_ORDER
                },
            },
            "sampling": {
                "seed": args.seed,
                "per_split_per_class": per_split_counts,
                "source_balance": (
                    "Within each class and split, equal quotas per source label "
                    "(remainder to the first labels in the list)."
                ),
                "filters": {
                    "single_hand_only": True,
                    "single_label_only": True,
                    "allowed_coordinate_margin": args.coord_margin,
                    "min_wrist_middle_mcp_distance": args.min_palm_size,
                    "finite_2d_landmarks": True,
                },
                "official_split_preserved": True,
            },
            "source": {
                "dataset": "HaGRIDv2",
                "repository": SOURCE_REPO,
                "annotation_archive_url": args.zip_url,
                "annotation_entry_pattern": "annotations/{split}/{source_label}.json",
                "annotation_archive_note": (
                    "Official annotations_with_landmarks ZIP; this repository "
                    "does not redistribute the source images."
                ),
                "license": {
                    "name": "HaGRID Public License (attribution + conditions reserved; variant of CC BY-SA 4.0)",
                    "url": SOURCE_LICENSE_URL,
                    "local_file": "LICENSE_HaGRIDv2_en.pdf",
                    "license_ref": "LicenseRef-HaGRIDv2",
                },
                "authors": [
                    "Alexander Kapitanov",
                    "Andrey Makhlyarchuk",
                    "Karina Kvanchiani",
                    "Aleksandr Nagaev",
                    "Roman Kraynov",
                    "Anton Nuzhdin",
                ],
                "citation": [
                    "@misc{nuzhdin2024hagridv21mimagesstatic, title={HaGRIDv2: 1M Images for Static and Dynamic Hand Gesture Recognition}, author={Anton Nuzhdin and Alexander Nagaev and Alexander Sautin and Alexander Kapitanov and Karina Kvanchiani}, year={2024}, eprint={2412.01508}, archivePrefix={arXiv}, primaryClass={cs.CV}, url={https://arxiv.org/abs/2412.01508}}",
                    "@InProceedings{Kapitanov_2024_WACV, author={Kapitanov, Alexander and Kvanchiani, Karina and Nagaev, Alexander and Kraynov, Roman and Makhliarchuk, Andrei}, title={HaGRID -- HAnd Gesture Recognition Image Dataset}, booktitle={Proceedings of the IEEE/CVF Winter Conference on Applications of Computer Vision (WACV)}, year={2024}}",
                ],
            },
            "license_notice": (
                "This curated landmark subset is an Adapted Material of HaGRIDv2 "
                "and is provided under the same HaGRID Public License. Keep the "
                "attribution and license notice when redistributing or modifying it."
            ),
            "validation": {
                "balanced_classes": True,
                "subject_disjoint_splits": True,
                "subject_overlap_counts": overlap,
                "duplicate_image_ids": 0,
                "serialized_landmark_shape": "21x2",
            },
            "builder": {
                "script": "scripts/build_hagrid_gesture_dataset.py",
                "command": (
                    "python scripts/build_hagrid_gesture_dataset.py "
                    f"--out {args.out.as_posix()} "
                    f"--train-per-class {args.train_per_class} "
                    f"--val-per-class {args.val_per_class} "
                    f"--test-per-class {args.test_per_class} "
                    f"--seed {args.seed}"
                ),
            },
            "limitations": [
                "Source data are static images, not continuous webcam video; each sample is one frame.",
                "Only 2D (x,y) landmarks are available; the frontend also produces z, which is not used here.",
                "HaGRIDv2's landmark annotations were produced automatically and may contain noisy hands.",
                "The four classes follow HaGRIDv2 gesture conventions; 'rock' is the index+pinky sign used as 结印 in the game.",
                "No rejection/unknown class is included.",
                "Subject split isolation is inherited from HaGRIDv2; webcam domain shift is still possible.",
            ],
        }

        manifest_path = args.out / "manifest.json"
        manifest_path.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        log(f"Wrote manifest: {manifest_path}")
        split_summary = ", ".join(
            f"{split}={split_stats[split]['total']}" for split in SPLITS
        )
        log(
            "Done. Total samples: "
            f"{len(all_samples)} across {len(TARGET_ORDER)} classes "
            f"({split_summary})."
        )
        return 0
    finally:
        if zip_file is not None:
            zip_file.close()
        if remote_file is not None:
            remote_file.close()


if __name__ == "__main__":
    sys.exit(main())
