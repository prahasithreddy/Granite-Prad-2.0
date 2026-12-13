import json
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from sqlalchemy import select

from app.models import Assessment, Buyer, Contact, Evidence, Product


def safe_cell(value):
    if isinstance(value, (dict, list)):
        value = json.dumps(value, ensure_ascii=False)
    if isinstance(value, str):
        value = "".join(c for c in value if ord(c) >= 32 or c in "\n\r\t")[:32000]
        if value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r")):
            value = "'" + value
    return value


def workbook(db) -> BytesIO:
    book = Workbook()
    book.remove(book.active)

    def sheet(name, headers, rows):
        ws = book.create_sheet(name)
        ws.append(headers)
        for row in rows:
            ws.append([safe_cell(value) for value in row])
        for cell in ws[1]:
            cell.font = Font(color="FFFFFF", bold=True)
            cell.fill = PatternFill("solid", fgColor="142D3B")
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        for column in ws.columns:
            ws.column_dimensions[column[0].column_letter].width = 25

    def records(name, model, fields):
        sheet(name, fields, ([getattr(row, key) for key in fields] for row in db.scalars(select(model))))

    records("01_Product_Master", Product, ["id", "name", "category", "description", "variety", "finish", "status", "target_countries", "search_keywords"])
    records("02_Buyer_Master", Buyer, ["id", "name", "country", "website", "description", "buyer_category", "address", "verification_state", "activity_status", "priority", "quality_score"])
    records("03_Contacts", Contact, ["id", "buyer_id", "name", "email", "phone", "role", "social_platform", "social_url", "address", "email_status", "phone_status", "source_url"])
    latest = {}
    for assessment in db.scalars(select(Assessment).order_by(Assessment.created_at)):
        latest[assessment.buyer_id] = assessment
    sheet("04_Buyer_Product_Match", ["buyer_id", "product_id", "product_name", "level", "confidence", "reasons"],
          ([a.buyer_id, m["product_id"], m["product_name"], m["level"], m["confidence"], m["reasons"]]
           for a in latest.values() for m in a.result["matches"]))
    sheet("05_Trade_Activity", ["buyer_id", "shipment_date", "quantity", "unit", "source"], [])
    sheet("06_Capacity_Analysis", ["buyer_id", "value", "unit", "period", "capacity_type", "methodology", "source"], [])
    sheet("07_Lead_Qualification", ["buyer_id", "priority", "reasons", "rule_version", "outreach_ready"],
          ([a.buyer_id, a.result["priority"], a.result["reasons"], a.rule_version, False] for a in latest.values()))
    records("08_Source_Records", Evidence, ["id", "buyer_id", "kind", "field", "value", "source_url", "excerpt", "collected_at"])
    sheet("09_Data_Quality", ["buyer_id", "score", "missing_fields", "assessed_at"],
          ([a.buyer_id, a.result["quality_score"], a.result["missing_fields"], a.created_at] for a in latest.values()))
    sheet("10_Email_Queue", ["id", "buyer_id", "status", "scheduled_at"], [])
    sheet("11_Email_Log", ["id", "message_id", "status", "timestamp"], [])
    sheet("12_Replies", ["id", "buyer_id", "classification", "received_at"], [])
    sheet("13_Do_Not_Contact", ["id", "scope", "identifier", "reason", "created_at"], [])
    stream = BytesIO()
    book.save(stream)
    stream.seek(0)
    return stream