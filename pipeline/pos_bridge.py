from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
from pathlib import Path


def _parse_store_time(row: dict) -> str:
    raw = f"{row['order_date']} {row['order_time']}"
    for fmt in ("%d-%m-%Y %H:%M:%S", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(raw, fmt).replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")
        except ValueError:
            continue
    raise ValueError(f"unsupported POS datetime: {raw}")


def convert_pos_csv(input_path: Path, output_path: Path, store_id: str = "STORE_BLR_002") -> int:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    seen: set[str] = set()
    rows: list[dict] = []
    with input_path.open("r", encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            transaction_id = row.get("invoice_number") or row.get("order_id")
            if not transaction_id or transaction_id in seen:
                continue
            seen.add(transaction_id)
            rows.append(
                {
                    "store_id": store_id,
                    "transaction_id": transaction_id,
                    "timestamp": _parse_store_time(row),
                    "basket_value_inr": row.get("total_amount") or row.get("NMV") or 0,
                }
            )

    with output_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["store_id", "transaction_id", "timestamp", "basket_value_inr"])
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="Convert raw Purplle store sales CSV into challenge POS schema.")
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", default="sample_data/pos_transactions.csv")
    parser.add_argument("--store-id", default="STORE_BLR_002")
    args = parser.parse_args()
    count = convert_pos_csv(Path(args.input), Path(args.output), args.store_id)
    print({"output": args.output, "transactions": count})


if __name__ == "__main__":
    main()
