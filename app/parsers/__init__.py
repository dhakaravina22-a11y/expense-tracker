from app.parsers.base import ParserRegistry
from app.parsers.csv_parser import CsvStatementParser
from app.parsers.excel_parser import ExcelStatementParser
from app.parsers.pdf_parser import PdfStatementParser


def build_parser_registry() -> ParserRegistry:
    registry = ParserRegistry()
    registry.register("CSV", CsvStatementParser())
    registry.register("EXCEL", ExcelStatementParser())
    registry.register("PDF", PdfStatementParser())
    return registry
