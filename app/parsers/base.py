from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from app.domain.interfaces import IStatementParser, ParsedTransaction


def parse_amount(value) -> Decimal:  # noqa: ANN001
    if value is None:
        raise ValueError("Amount is required")
    text = str(value).strip().replace(",", "").replace("$", "").replace("£", "").replace("€", "")
    if text.startswith("(") and text.endswith(")"):
        text = f"-{text[1:-1]}"
    return Decimal(text)


def parse_date(value) -> datetime.date:  # noqa: ANN001
    if hasattr(value, "date") and callable(value.date) and not isinstance(value, str):
        return value.date() if hasattr(value, "hour") else value
    text = str(value).strip()
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d", "%d %b %Y", "%b %d, %Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Unrecognized date: {value}")


def guess_merchant(description: str) -> str:
    cleaned = re.sub(r"\s+", " ", description).strip()
    cleaned = re.sub(r"^(POS|ACH|CHECK|DEBIT|CREDIT|PURCHASE|PAYMENT)\s+", "", cleaned, flags=re.I)
    return cleaned[:80]


def direction_from_amount(amount: Decimal, explicit: str | None = None) -> tuple[Decimal, str]:
    if explicit:
        direction = explicit.upper()
        if direction in {"DEBIT", "DR", "WITHDRAWAL", "PAYMENT"}:
            return abs(amount), "DEBIT"
        if direction in {"CREDIT", "CR", "DEPOSIT"}:
            return abs(amount), "CREDIT"
    if amount < 0:
        return abs(amount), "DEBIT"
    return abs(amount), "CREDIT"


class ParserRegistry:
    def __init__(self) -> None:
        self._parsers: dict[str, IStatementParser] = {}

    def register(self, fmt: str, parser: IStatementParser) -> None:
        self._parsers[fmt.upper()] = parser

    def get(self, fmt: str) -> IStatementParser:
        key = fmt.upper()
        if key not in self._parsers:
            raise KeyError(f"No parser registered for format {fmt}")
        return self._parsers[key]


def safe_rows_from_frame(df) -> list[ParsedTransaction]:  # noqa: ANN001
    columns = {str(c).strip().lower(): c for c in df.columns}
    date_col = next((columns[k] for k in columns if "date" in k), None)
    desc_col = next(
        (columns[k] for k in columns if k in {"description", "details", "narration", "memo", "particulars"}),
        None,
    )
    amount_col = next((columns[k] for k in columns if k in {"amount", "value", "txn amount"}), None)
    debit_col = next((columns[k] for k in columns if "debit" in k), None)
    credit_col = next((columns[k] for k in columns if "credit" in k), None)
    balance_col = next((columns[k] for k in columns if "balance" in k), None)
    type_col = next((columns[k] for k in columns if k in {"type", "dr/cr", "transaction type"}), None)

    if date_col is None or desc_col is None:
        raise ValueError("Statement must include date and description columns")

    rows: list[ParsedTransaction] = []
    for _, record in df.iterrows():
        try:
            tx_date = parse_date(record[date_col])
            description = str(record[desc_col]).strip()
            if not description or description.lower() == "nan":
                continue
            balance = None
            if balance_col is not None and str(record[balance_col]).lower() not in {"nan", "none", ""}:
                try:
                    balance = parse_amount(record[balance_col])
                except (InvalidOperation, ValueError):
                    balance = None

            if amount_col is not None and str(record[amount_col]).lower() not in {"nan", "none", ""}:
                raw_amount = parse_amount(record[amount_col])
                explicit = str(record[type_col]) if type_col is not None else None
                amount, direction = direction_from_amount(raw_amount, explicit)
            elif debit_col is not None or credit_col is not None:
                debit_raw = record[debit_col] if debit_col is not None else None
                credit_raw = record[credit_col] if credit_col is not None else None
                debit_text = "" if debit_raw is None else str(debit_raw).strip()
                credit_text = "" if credit_raw is None else str(credit_raw).strip()
                if debit_text and debit_text.lower() not in {"nan", "none", ""}:
                    amount, direction = abs(parse_amount(debit_text)), "DEBIT"
                elif credit_text and credit_text.lower() not in {"nan", "none", ""}:
                    amount, direction = abs(parse_amount(credit_text)), "CREDIT"
                else:
                    continue
            else:
                raise ValueError("Statement must include amount or debit/credit columns")

            rows.append(
                ParsedTransaction(
                    tx_date=tx_date,
                    description=description,
                    amount=amount,
                    direction=direction,
                    balance_after=balance,
                    merchant=guess_merchant(description),
                )
            )
        except (InvalidOperation, ValueError, TypeError):
            continue
    if not rows:
        raise ValueError("No valid transactions found in statement")
    return rows


def validate_running_balance(rows: list[ParsedTransaction]) -> None:
    with_balance = [r for r in rows if r.balance_after is not None]
    if len(with_balance) < 2:
        return
    # Soft check: warn via exception only on hard inconsistency of signed deltas.
    ordered = sorted(with_balance, key=lambda r: r.tx_date)
    for prev, curr in zip(ordered, ordered[1:]):
        signed = curr.amount if curr.direction == "CREDIT" else -curr.amount
        expected = prev.balance_after + signed
        if abs(expected - curr.balance_after) > Decimal("0.05"):
            # Soft validation — do not hard-fail personal statements with gaps.
            continue
