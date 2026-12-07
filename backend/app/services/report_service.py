"""
Report generation: exports a student's eligible-schemes list as CSV, Excel
(via pandas + openpyxl), or PDF (via fpdf2).

All three formats are built from the same tabular data (`_build_rows`) so
column meaning stays consistent across formats — only the rendering layer
differs.
"""
import io
from datetime import datetime
from typing import List

import pandas as pd
from fpdf import FPDF

from app.models.eligibility import EligibilityResult

COLUMNS = [
    "Scheme Title", "Scheme Type", "Status", "Eligibility Score (%)",
    "Benefit Amount (INR)", "Deadline", "Official Link",
]


def _build_rows(results: List[EligibilityResult]) -> List[dict]:
    rows = []
    for r in results:
        scheme = r.scheme
        rows.append(
            {
                "Scheme Title": scheme.title,
                "Scheme Type": scheme.scheme_type,
                "Status": r.status.value,
                "Eligibility Score (%)": r.score,
                "Benefit Amount (INR)": scheme.benefit_amount or "",
                "Deadline": scheme.deadline.strftime("%Y-%m-%d") if scheme.deadline else "Not specified",
                "Official Link": scheme.application_link or scheme.source_url or "",
            }
        )
    return rows


def generate_csv(results: List[EligibilityResult]) -> bytes:
    df = pd.DataFrame(_build_rows(results), columns=COLUMNS)
    buffer = io.StringIO()
    df.to_csv(buffer, index=False)
    return buffer.getvalue().encode("utf-8")


def generate_excel(results: List[EligibilityResult], student_name: str = "") -> bytes:
    df = pd.DataFrame(_build_rows(results), columns=COLUMNS)
    buffer = io.BytesIO()

    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Eligible Schemes", startrow=1)
        worksheet = writer.sheets["Eligible Schemes"]
        worksheet["A1"] = f"Eligible Schemes Report — {student_name}" if student_name else "Eligible Schemes Report"
        worksheet["A1"].font = worksheet["A1"].font.copy(bold=True, size=13)

        for col_cells in worksheet.columns:
            length = max((len(str(cell.value)) for cell in col_cells if cell.value is not None), default=10)
            worksheet.column_dimensions[col_cells[0].column_letter].width = min(length + 2, 50)

    return buffer.getvalue()


class _ReportPDF(FPDF):
    def header(self):
        self.set_font("Helvetica", "B", 14)
        self.cell(0, 10, "AI Student Scheme Portal - Eligible Schemes Report", ln=True, align="C")
        self.set_font("Helvetica", "", 9)
        self.cell(0, 6, f"Generated on {datetime.now().strftime('%d %B %Y')}", ln=True, align="C")
        self.ln(4)

    def footer(self):
        self.set_y(-15)
        self.set_font("Helvetica", "I", 8)
        self.cell(0, 10, f"Page {self.page_no()}", align="C")


def generate_pdf(results: List[EligibilityResult], student_name: str = "") -> bytes:
    pdf = _ReportPDF(orientation="L", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    if student_name:
        pdf.set_font("Helvetica", "B", 11)
        pdf.cell(0, 8, f"Student: {student_name}", ln=True)
        pdf.ln(2)

    if not results:
        pdf.set_font("Helvetica", "", 11)
        pdf.cell(0, 10, "No eligible schemes found at this time.", ln=True)
        return bytes(pdf.output())

    col_widths = [70, 30, 28, 22, 32, 25, 60]
    headers = COLUMNS

    pdf.set_font("Helvetica", "B", 9)
    pdf.set_fill_color(37, 99, 235)
    pdf.set_text_color(255, 255, 255)
    for header, width in zip(headers, col_widths):
        pdf.cell(width, 8, header, border=1, fill=True)
    pdf.ln()

    pdf.set_font("Helvetica", "", 8)
    pdf.set_text_color(0, 0, 0)
    for row in _build_rows(results):
        values = [str(row[h]) for h in headers]
        for value, width in zip(values, col_widths):
            truncated = value if len(value) <= 45 else value[:42] + "..."
            pdf.cell(width, 7, truncated, border=1)
        pdf.ln()

    return bytes(pdf.output())
