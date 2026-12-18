"""Generate and idempotently seed deterministic ShopSphere history."""

from __future__ import annotations

import random
import sys
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database.supabase import get_supabase_client

SEED = 20250301
COMPLAINT_COUNT = 100
NAMESPACE = uuid.UUID("b6bf9a90-10d5-4c5f-91c7-2185c18a9c6c")

LOCATIONS = ["Hyderabad", "Bengaluru", "Mumbai", "Chennai", "Pune", "Delhi"]
PAYMENT_METHODS = ["UPI", "Credit Card", "Debit Card", "COD", "Net Banking", "Wallet", "Other"]
CATEGORY_COUNTS = {
    "refund_delay": 30,
    "delivery_delay": 25,
    "wrong_product": 15,
    "product_quality": 15,
    "order_cancellation": 15,
}
PRODUCTS = {
    "refund_delay": ["wireless earbuds", "running shoes", "air fryer", "cotton kurta", "smartwatch"],
    "delivery_delay": ["office chair", "phone case", "laptop stand", "bedsheet set", "blender"],
    "wrong_product": ["mechanical keyboard", "men's jacket", "LED desk lamp", "water bottle", "backpack"],
    "product_quality": ["yoga mat", "power bank", "coffee maker", "Bluetooth speaker", "jeans"],
    "order_cancellation": ["gaming mouse", "formal shirt", "robot vacuum", "study table", "sunscreen"],
}
CAUSES = {
    "refund_delay": [
        "Payment gateway reconciliation delay",
        "Merchant refund approval was queued",
        "Beneficiary bank processing delay",
        "Refund account details did not match",
        "Weekend settlement window affected processing",
    ],
    "delivery_delay": [
        "Regional sorting centre backlog",
        "Last-mile carrier capacity issue",
        "Address verification hold",
        "Weather disruption on the route",
        "Inventory transfer between fulfilment centres",
    ],
    "wrong_product": [
        "Pick-list mismatch at the fulfilment centre",
        "Barcode scan mapped to a similar SKU",
        "Seller inventory was incorrectly labelled",
        "Multi-item packing station error",
    ],
    "product_quality": [
        "Transit damage before delivery",
        "Supplier batch defect",
        "Inadequate protective packaging",
        "Product specification mismatch",
    ],
    "order_cancellation": [
        "Payment authorization expired",
        "Inventory reservation was released",
        "Customer cancellation request was delayed in the queue",
        "Fraud review held the order past the fulfilment window",
    ],
}


def stable_uuid(kind: str, key: str) -> str:
    return str(uuid.uuid5(NAMESPACE, f"{kind}:{key}"))


def _utc_iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat()


def _category_for_index(index: int) -> str:
    for category, count in CATEGORY_COUNTS.items():
        if index <= count:
            return category
        index -= count
    raise ValueError("Complaint index exceeds configured distribution")


def generate_dataset() -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Return deterministic complaint, investigation and resolution rows."""
    rng = random.Random(SEED)
    complaints: list[dict[str, Any]] = []
    investigations: list[dict[str, Any]] = []
    resolutions: list[dict[str, Any]] = []
    base_date = date(2024, 1, 8)
    status_cycle = ["open", "investigating", "resolved", "closed", "open", "resolved"]

    for index in range(1, COMPLAINT_COUNT + 1):
        complaint_id = f"C{index:03d}"
        category = _category_for_index(index)
        product = rng.choice(PRODUCTS[category])
        payment_method = rng.choice(PAYMENT_METHODS)
        location = rng.choice(LOCATIONS)
        order_date = base_date + timedelta(days=rng.randint(0, 650))
        delay_days = rng.randint(2, 16) if category in {"refund_delay", "delivery_delay"} else None
        status = status_cycle[(index + rng.randint(0, 3)) % len(status_cycle)]
        complaint_created = datetime.combine(order_date, datetime.min.time(), tzinfo=timezone.utc) + timedelta(days=rng.randint(1, 12))
        if category == "refund_delay":
            description = f"I cancelled my {product} order from {location}, but the {payment_method} refund has not arrived after {delay_days} days."
        elif category == "delivery_delay":
            description = f"The {product} was expected in {location}, but tracking has shown no movement and delivery is {delay_days} days late."
        elif category == "wrong_product":
            description = f"My order for a {product} arrived in {location}, but the package contains a different item than the one shown at checkout."
        elif category == "product_quality":
            description = f"The {product} delivered to {location} has a noticeable defect after the first use and does not match the expected quality."
        else:
            description = f"My {product} order for {location} was cancelled before dispatch even though payment through {payment_method} was accepted."

        complaints.append({
            "id": stable_uuid("complaint", complaint_id),
            "complaint_id": complaint_id,
            "category": category,
            "description": description,
            "product": product,
            "payment_method": payment_method,
            "location": location,
            "order_date": order_date.isoformat(),
            "delay_days": delay_days,
            "status": status,
            "created_at": _utc_iso(complaint_created),
            "updated_at": _utc_iso(complaint_created),
        })

        cause = rng.choice(CAUSES[category])
        evidence_count = rng.randint(0, 4)
        is_confirmed = index % 7 in {0, 1} and evidence_count >= 2
        investigation_status = "confirmed" if is_confirmed else rng.choice(["pending", "investigating", "inconclusive", "rejected"])
        confirmed_cause = cause if is_confirmed else None
        investigation_key = f"{complaint_id}:1"
        investigations.append({
            "id": stable_uuid("investigation", investigation_key),
            "complaint_id": stable_uuid("complaint", complaint_id),
            "suspected_cause": cause,
            "confirmed_cause": confirmed_cause,
            "evidence_count": evidence_count,
            "confidence": round(min(0.98, 0.45 + evidence_count * 0.12), 3) if is_confirmed else None,
            "investigation_status": investigation_status,
            "notes": "Confirmed by repeated operational evidence." if is_confirmed else "Initial hypothesis retained without sufficient verification.",
        })
        if index % 15 == 0:
            investigations.append({
                "id": stable_uuid("investigation", f"{complaint_id}:2"),
                "complaint_id": stable_uuid("complaint", complaint_id),
                "suspected_cause": rng.choice(CAUSES[category]),
                "confirmed_cause": None,
                "evidence_count": 1,
                "confidence": None,
                "investigation_status": "inconclusive",
                "notes": "Follow-up review did not establish a verified root cause.",
            })

        outcome = ["successful", "failed", "temporary", "pending"][index % 4]
        outcome_verified = outcome in {"successful", "failed"} and index % 5 != 0
        resolutions.append({
            "id": stable_uuid("resolution", f"{complaint_id}:1"),
            "complaint_id": stable_uuid("complaint", complaint_id),
            "action_taken": rng.choice([
                "Support escalation to the operations queue",
                "Replacement or return pickup arranged",
                "Payment gateway case opened",
                "Carrier investigation requested",
                "Order cancellation and refund initiated",
            ]),
            "outcome": outcome,
            "outcome_verified": outcome_verified,
            "resolution_date": None if outcome == "pending" else _utc_iso(complaint_created + timedelta(days=rng.randint(1, 8))),
            "recurrence_observed": None if outcome == "pending" else (outcome != "successful" or index % 9 == 0),
            "notes": "Customer confirmation received." if outcome_verified else "Outcome remains unverified or requires follow-up.",
        })
        if index % 10 == 0:
            resolutions.append({
                "id": stable_uuid("resolution", f"{complaint_id}:2"),
                "complaint_id": stable_uuid("complaint", complaint_id),
                "action_taken": "Second intervention after the initial outcome recurred",
                "outcome": "successful" if index % 20 == 0 else "temporary",
                "outcome_verified": index % 20 == 0,
                "resolution_date": _utc_iso(complaint_created + timedelta(days=12)),
                "recurrence_observed": True,
                "notes": "Follow-up attempt retained as a separate historical resolution.",
            })

    return complaints, investigations, resolutions


def _upsert(client: Any, table: str, rows: list[dict[str, Any]], conflict: str) -> None:
    if rows:
        response = client.table(table).upsert(rows, on_conflict=conflict).execute()
        if getattr(response, "error", None):
            raise RuntimeError(f"Failed to upsert {table}: {response.error}")


def seed_data(client: Any | None = None) -> dict[str, int]:
    """Upsert all deterministic rows and return insertion/upsert counts."""
    resolved_client = client or get_supabase_client()
    if resolved_client is None:
        raise RuntimeError("Supabase credentials are not configured")
    complaints, investigations, resolutions = generate_dataset()
    _upsert(resolved_client, "complaints", complaints, "complaint_id")
    _upsert(resolved_client, "investigations", investigations, "id")
    _upsert(resolved_client, "resolutions", resolutions, "id")
    return {
        "complaints": len(complaints),
        "investigations": len(investigations),
        "resolutions": len(resolutions),
    }


def main() -> int:
    print("ComplaintOS Dataset Seeding")
    try:
        summary = seed_data()
    except Exception as exc:
        print(f"Seeding failed: {exc}", file=sys.stderr)
        return 1
    print(f"Complaints inserted: {summary['complaints']}")
    print(f"Investigations inserted: {summary['investigations']}")
    print(f"Resolutions inserted: {summary['resolutions']}")
    print("\nSeeding completed successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
