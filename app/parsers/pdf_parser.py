from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from pathlib import Path

import pdfplumber

from app.domain.interfaces import IStatementParser, ParsedTransaction
from app.parsers.base import direction_from_amount, guess_merchant, parse_amount, parse_date, validate_running_balance

DATE_AMOUNT = re.compile(
    r"(?P<date>\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{4}-\d{2}-\d{2})\s+"
    r"(?P<desc>.+?)\s+"
    r"(?P<amount>-?\$?\d[\d,]*\.\d{2})\s*"
    r"(?P<balance>-?\$?\d[\d,]*\.\d{2})?$"
)


class PdfStatementParser(IStatementParser):
    def parse(self, path: Path, password: str | None = None) -> list[ParsedTransaction]:
        rows: list[ParsedTransaction] = []
        with pdfplumber.open(path, password=password) as pdf:
            for page in pdf.pages:
                tables = page.extract_tables() or []
                for table in tables:
                    if not table or len(table) < 2:
                        continue
                    header = [str(c or "").strip().lower() for c in table[0]]
                    if any("date" in h for h in header) and any(
                        h in {"description", "details", "narration", "memo"} or "desc" in h for h in header
                    ):
                        import pandas as pd

                        from app.parsers.base import safe_rows_from_frame

                        df = pd.DataFrame(table[1:], columns=table[0])
                        try:
                            rows.extend(safe_rows_from_frame(df))
                            continue
                        except ValueError:
                            pass
                text = page.extract_text() or ""
                for line in text.splitlines():
                    match = DATE_AMOUNT.search(line.strip())
                    if not match:
                        continue
                    try:
                        amount, direction = direction_from_amount(parse_amount(match.group("amount")))
                        balance = None
                        if match.group("balance"):
                            try:
                                balance = parse_amount(match.group("balance"))
                            except (InvalidOperation, ValueError):
                                balance = None
                        desc = match.group("desc").strip()
                        rows.append(
                            ParsedTransaction(
                                tx_date=parse_date(match.group("date")),
                                description=desc,
                                amount=amount,
                                direction=direction,
                                balance_after=balance,
                                merchant=guess_merchant(desc),
                            )
                        )
                    except (InvalidOperation, ValueError):
                        continue
        if not rows:
            raise ValueError("Could not extract transactions from PDF")
        # De-dupe identical extracted lines
        unique: list[ParsedTransaction] = []
        seen: set[tuple] = set()
        for row in rows:
            key = (row.tx_date, row.description, row.amount, row.direction)
            if key in seen:
                continue
            seen.add(key)
            unique.append(row)
        validate_running_balance(unique)
        return unique
