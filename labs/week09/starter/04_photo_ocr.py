"""Compare a layout-based OCR baseline on the same photographed invoice."""

import argparse
import hashlib
from importlib.metadata import version
import io
import json
from pathlib import Path
import re
from datetime import datetime
from time import perf_counter

from rapidocr_onnxruntime import RapidOCR
from checks import classify, run_checks, tally
from perturb import SWEEP, apply_variant

LABELS = {"net_amount": r"\bnet\s*amount\b", "vat_amount": r"\bvat\b",
          "total_amount": r"\btotal\s*amount\b"}
AMOUNT = r"(?<!\d)\d+[.,]\d{2}(?!\d)"


def amount_for(label, lines):
    """Use a named row and return no amount if alignment is ambiguous."""
    anchors = [line for line in lines if re.search(label, line[1], re.IGNORECASE)]
    if len(anchors) != 1:
        return None
    box, label_text, _ = anchors[0]
    inline_values = re.findall(AMOUNT, label_text)
    if len(inline_values) == 1:
        return inline_values[0]

    x_right = max(point[0] for point in box)
    x_mid = sum(point[0] for point in box) / 4
    y_mid = sum(point[1] for point in box) / 4
    height = abs(box[3][1] - box[0][1])
    tilt = (box[1][1] - box[0][1]) / max(1, box[1][0] - box[0][0])
    candidates = []
    for candidate_box, candidate_text, _ in lines:
        values = re.findall(AMOUNT, candidate_text)
        candidate_x = sum(point[0] for point in candidate_box) / 4
        candidate_y = sum(point[1] for point in candidate_box) / 4
        distance = abs(candidate_y - (y_mid + tilt * (candidate_x - x_mid)))
        if len(values) == 1 and candidate_x >= x_right and distance <= max(4, height):
            candidates.append(values[0])
    return candidates[0] if len(candidates) == 1 else None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--photo", type=Path, required=True)
    parser.add_argument("--truth", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    truth = json.loads(args.truth.read_text(encoding="utf-8"))
    engine = RapidOCR(intra_op_num_threads=2, inter_op_num_threads=1)
    record = {"source": "local OCR baseline", "engine": "RapidOCR/ONNX Runtime",
              "version": version("rapidocr-onnxruntime"), "onnxruntime": version("onnxruntime"),
              "run_date": datetime.now().astimezone().isoformat(timespec="seconds"),
              "threads": {"intra_op": 2, "inter_op": 1},
              "photo_sha256": hashlib.sha256(args.photo.read_bytes()).hexdigest(),
              "rows": []}
    for variant in SWEEP:
        with io.BytesIO() as data:
            apply_variant(args.photo, variant).save(data, "PNG")
            started = perf_counter()
            lines, _ = engine(data.getvalue())
            elapsed = perf_counter() - started
        lines = lines or []
        text = " ".join(line[1] for line in lines)
        invoice = re.search(r"\bINV-\d{3}-LU\b", text)
        purchase_order = re.search(r"\bPO-\d{4}-\d{4}\b", text)
        fields = {"invoice_number": invoice.group() if invoice else None,
                  "purchase_order": purchase_order.group() if purchase_order else None,
                  "currency": "EUR" if re.search(r"\bEUR\b", text) else None,
                  **{name: amount_for(label, lines) for name, label in LABELS.items()}}
        report = run_checks(fields)
        record["rows"].append({"variant": variant, "outcome": classify(truth, report),
                               "elapsed_s": round(elapsed, 3), "fields": fields,
                               "checks_fired": report.fired, "parsed": report.parsed,
                               "recognized_lines": [line[1] for line in lines]})
        print(record["rows"][-1], flush=True)
    record["tally"] = tally(record["rows"])
    args.output.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
