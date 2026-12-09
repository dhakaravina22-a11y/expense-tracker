from __future__ import annotations

from pathlib import Path

import pandas as pd

from app.domain.interfaces import IStatementParser, ParsedTransaction
from app.parsers.base import safe_rows_from_frame, validate_running_balance


class ExcelStatementParser(IStatementParser):
    def parse(self, path: Path, password: str | None = None) -> list[ParsedTransaction]:
        df = pd.read_excel(path)
        rows = safe_rows_from_frame(df)
        validate_running_balance(rows)
        return rows
