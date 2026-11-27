"""Build a cached, formula-driven Excel baseline snapshot from public UCI data.

Power Query connections are installed manually; see the refresh guide. The
Python build does not claim to execute Microsoft Excel or Power Query.
"""
from __future__ import annotations

import argparse
import html
import math
import re
import sys
import zipfile
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import pandas as pd
from openpyxl import Workbook, load_workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.chart.data_source import AxDataSource, NumData, NumVal, StrData, StrRef, StrVal
from openpyxl.chart.label import DataLabelList
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.utils.datetime import to_excel
from openpyxl.worksheet.table import Table, TableStyleInfo
from openpyxl.workbook.properties import CalcProperties
from openpyxl.writer.theme import theme_xml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.rfm_engine import load_rules, run_rfm_pipeline, sanitize_excel_text  

NAVY = "16324F"
COPPER = "C85A32"
BLUE = "2B6CB0"
GREEN = "276749"
RED = "9B2C2C"
INK = "1F2937"
MUTED = "596A7B"
PALE = "F0F5F9"
WHITE = "FFFFFF"
BORDER = "D8E2EA"
MONEY = '#,##0.00;[Red](#,##0.00);0.00'
INT = '#,##0;[Red](#,##0);0'
PCT = '0.00%;[Red](0.00%);0.00%'
CAP = 20000


def half_up(value, places=2):
    quant = Decimal(1).scaleb(-places)
    return float(Decimal(str(value)).quantize(quant, rounding=ROUND_HALF_UP))


def clean_value(x):
    if x is None or (not isinstance(x, (list, dict)) and pd.isna(x)):
        return None
    if isinstance(x, str):
        return sanitize_excel_text(x)
    if hasattr(x, "item"):
        return x.item()
    return x


def title(ws, heading, subtitle, last="L"):
    ws.sheet_view.showGridLines = False
    ws.merge_cells(f"A1:{last}2")
    c = ws["A1"]
    c.value = heading
    c.font = Font(name="Aptos", size=19, bold=True, color=WHITE)
    c.fill = PatternFill("solid", fgColor=NAVY)
    c.alignment = Alignment(vertical="center", indent=1)
    for row in ws[f"A1:{last}2"]:
        for cell in row:
            cell.fill = PatternFill("solid", fgColor=NAVY)
    ws.row_dimensions[1].height = 21
    ws.row_dimensions[2].height = 15
    ws.merge_cells(f"A3:{last}3")
    ws["A3"] = subtitle
    ws["A3"].font = Font(name="Aptos", size=10, color=MUTED, italic=True)
    ws["A3"].alignment = Alignment(vertical="center", wrap_text=True)
    ws.row_dimensions[3].height = 29


def table_header(ws, row, columns):
    for idx, value in enumerate(columns, 1):
        c = ws.cell(row, idx, value)
        c.font = Font(name="Aptos", size=10, bold=True, color=WHITE)
        c.fill = PatternFill("solid", fgColor=NAVY)
        c.alignment = Alignment(vertical="center", wrap_text=True)
        c.border = Border(bottom=Side(style="thin", color=COPPER))
    ws.row_dimensions[row].height = 30


def add_table(ws, name, header_row, rows, cols):

    if rows < 1:
        return
    ref = f"A{header_row}:{get_column_letter(cols)}{header_row+rows}"
    t = Table(displayName=name, ref=ref)
    t.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showFirstColumn=False, showLastColumn=False, showRowStripes=True, showColumnStripes=False)
    ws.add_table(t)


def write_df(ws, df, start=4, table_name=None):
    cols = list(df.columns)
    table_header(ws, start, cols)
    for ri, row in enumerate(df.itertuples(index=False, name=None), start + 1):
        for ci, value in enumerate(row, 1):
            c = ws.cell(ri, ci, clean_value(value))
            c.font = Font(name="Aptos", size=10, color=INK)
            c.alignment = Alignment(vertical="center")
            if cols[ci - 1] in {"gross_monetary", "return_monetary", "net_monetary", "net_amount", "raw_parsed_net_sum", "eligible_net_sum", "quarantined_net_sum", "lhs_value", "rhs_value", "variance"}:
                c.number_format = MONEY
    if table_name:
        add_table(ws, table_name, start, len(df), len(cols))
    ws.freeze_panes = f"B{start+1}"
    ws.auto_filter.ref = f"A{start}:{get_column_letter(len(cols))}{start + max(len(df),1)}"


def set_widths(ws, widths):
    for col, width in widths.items():
        ws.column_dimensions[col].width = width


def add_formula(ws, cell, formula, cache, cache_map):
    ws[cell] = formula
    ws[cell].font = Font(name="Aptos", size=10, color=INK)
    cache_map.setdefault(ws.title, {})[cell] = cache


def patch_formula_caches(path, cache_map, sheet_order):
    """Insert correct OpenXML cached results without changing live formulas."""
    replacements = {}
    for sheet, cells in cache_map.items():
        file = f"xl/worksheets/sheet{sheet_order.index(sheet)+1}.xml"
        replacements[file] = cells
    temporary = path.with_suffix(".cached.tmp")
    with zipfile.ZipFile(path, "r") as zin, zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zout:
        for entry in zin.infolist():
            data = zin.read(entry.filename)
            if entry.filename in replacements:
                xml = data.decode("utf-8")
                for coord, value in replacements[entry.filename].items():
                    pattern = rf'(<c\b[^>]*\br="{coord}"[^>]*>)(<f(?:\s[^>]*)?>.*?</f>)(?:<v>.*?</v>|<v\s*/>)(</c>)'
                    def replace(match):
                        start, formula, end = match.groups()
                        if isinstance(value, str) or value is None:
                            start = re.sub(r'\s+t="[^"]*"', '', start[:-1]) + ' t="str">'
                            result = "" if value is None else html.escape(value, quote=False)
                        else:
                            start = re.sub(r'\s+t="[^"]*"', '', start[:-1]) + ' t="n">'
                            if isinstance(value, bool):
                                result = "1" if value else "0"
                            else:
                                result = str(value)
                        return f"{start}{formula}<v>{result}</v>{end}"
                    xml, n = re.subn(pattern, replace, xml, count=1, flags=re.DOTALL)
                    if n != 1:
                        raise RuntimeError(f"Could not cache {sheet}!{coord}; matches={n}")
                data = xml.encode("utf-8")
            zout.writestr(entry, data)
    temporary.replace(path)


def chart(ws, values_col, heading, color, anchor, categories, values, fmt):
    c = BarChart()
    c.type = "bar"
    c.style = 10
    c.title = heading
    c.y_axis.title = "Segment"
    c.x_axis.title = "Customers" if values_col == 3 else "Net merchandise GBP"
    c.height = 9.8
    c.width = 22.2
    c.legend = None
    c.add_data(Reference(ws, min_col=values_col, min_row=7, max_row=15), titles_from_data=True)
    c.set_categories(Reference(ws, min_col=2, min_row=8, max_row=15))
    c.series[0].cat = AxDataSource(strRef=StrRef(f="'segment_summary'!$B$8:$B$15", strCache=StrData(ptCount=len(categories), pt=[StrVal(idx=i, v=x) for i, x in enumerate(categories)])))
    c.series[0].val.numRef.numCache = NumData(formatCode=fmt, ptCount=len(values), pt=[NumVal(idx=i, v=str(v)) for i, v in enumerate(values)])
    c.series[0].graphicalProperties.solidFill = color
    c.series[0].graphicalProperties.line.solidFill = color
    c.dataLabels = DataLabelList()
    c.dataLabels.showVal = True
    ws.add_chart(c, anchor)


def build(input_path=None, as_of=None, output_path=None, force=False):
    rules = load_rules()
    input_path = Path(input_path) if input_path else ROOT / "data/processed/transactions_baseline_2011_11.csv"
    output = Path(output_path) if output_path else ROOT / "workbook/excel_rfm.xlsx"
    if output.exists() and not force:
        raise FileExistsError(f"Output already exists: {output}. Choose a new path or explicitly use --force.")
    full = pd.read_csv(ROOT / "data/processed/transactions_full_2010_2011.csv", dtype=str, keep_default_na=False)
    source = pd.read_csv(input_path, dtype=str, keep_default_na=False)
    run = run_rfm_pipeline(source, as_of_date=as_of, rules=rules)
    if not (run.reconciliation.status == "PASS").all():
        raise ValueError("Cannot build workbook: a reconciliation check failed.")
    if len(run.customer_features) > CAP:
        raise ValueError(f"Cannot build workbook: {len(run.customer_features):,} customers exceed the {CAP:,}-row formula capacity.")
    wb = Workbook()


    compact_theme, removed = re.subn(r'\s*<a:font\s+script="[^"]+"\s+typeface="[^"]+"\s*/>', '', theme_xml)
    if removed == 0 or not compact_theme.isascii():
        raise ValueError("Could not create a portable workbook theme.")
    wb.loaded_theme = compact_theme.encode("ascii")
    wb.properties.creator = "fotroslab"
    wb.remove(wb.active)
    for name in ("Guide", "Inputs_Config", "Manual_Walkthrough", "customer_features", "segment_summary", "exceptions", "reconciliation", "currency_audit"):
        wb.create_sheet(name)
    wb.calculation = CalcProperties(calcMode="auto", fullCalcOnLoad=True, forceFullCalc=True)
    caches = {}


    ws = wb["Guide"]
    title(ws, "CUSTOMER SEGMENTATION | RFM LEDGER", "Self-initiated portfolio concept / planned demo; not a client engagement.", "L")
    set_widths(ws, {"A": 4, "B": 25, "C": 17, "D": 17, "E": 17, "F": 17, "G": 17, "H": 17, "I": 17, "J": 17, "K": 17, "L": 4})
    for cell, value in [("B5", "SAVED SNAPSHOT"), ("F5", "AS OF"), ("I5", "REPORTING CURRENCY"), ("B6", f"{len(run.customer_features):,} customers"), ("F6", run.as_of_date), ("I6", "GBP only")]: 
        ws[cell] = value
        ws[cell].font = Font(name="Aptos", size=10 if cell.endswith("5") else 14, bold=True, color=COPPER if cell.endswith("5") else NAVY)
    sections = [
        (8, "START HERE", "Open segment_summary for the formula-driven dashboard. The saved data is a static snapshot, not a live data connection."),
        (11, "VERIFY THE MATH", "Manual_Walkthrough uses 12 real UCI transactions. The exceptions, reconciliation and currency_audit sheets show exclusions and conservation checks."),
        (14, "ENABLE REFRESH", "The workbook is not pre-connected. Install the supplied Power Query scripts once and set the local CSV path in Inputs_Config. See docs/POWER_QUERY_AND_REFRESH_GUIDE.md."),
        (17, "AFTER REFRESH", "Change source_path and as_of_date, then Refresh All. Inspect all reconciliation checks, data quality, and the 20,000-customer capacity warning before use."),
        (20, "BOUNDARIES", "GBP merchandise only; returns netted; no inferred customer or sales uplift. The analysis uses a historical public dataset and is not a live CRM."),
        (23, "VALIDATION STATUS", "Python data and automated tests were executed. Native Excel Desktop Power Query refresh, Pivot execution, and visual rendering are UNVERIFIED in this Linux build."),
        (26, "SOURCE AND CREDIT", "UCI Machine Learning Repository, Online Retail, Daqing Chen, DOI 10.24432/C5BW33, CC BY 4.0. See data/DATA_PROVENANCE_AND_LICENSE.md."),
    ]
    for r, label, description in sections:
        ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=10)
        ws.cell(r, 2, label).font = Font(name="Aptos", size=10, bold=True, color=COPPER)
        ws.merge_cells(start_row=r+1, start_column=2, end_row=r+1, end_column=10)
        c = ws.cell(r+1, 2, description)
        c.font = Font(name="Aptos", size=11, color=INK)
        c.alignment = Alignment(wrap_text=True, vertical="center")
        ws.row_dimensions[r+1].height = 32
    ws.freeze_panes = "B5"
    ws.sheet_properties.pageSetUpPr.fitToPage = True


    ws = wb["Inputs_Config"]
    title(ws, "INPUTS & CONFIGURATION", "Edit only the three value cells; date and path take effect after Power Query has been installed and refreshed.", "H")
    set_widths(ws, {"A": 24, "B": 82, "C": 20, "D": 20, "E": 20, "F": 18, "G": 18, "H": 18})
    table_header(ws, 5, ["parameter", "value"])
    for r, key, value in [(6, "as_of_date", run.as_of_date), (7, "source_path", "ENTER_ABSOLUTE_PATH_TO_CSV"), (8, "reporting_currency", "GBP")]:
        ws.cell(r,1,key); ws.cell(r,2,value)
        for col in (1,2):
            ws.cell(r,col).font = Font(name="Aptos", size=11, color=INK)
        ws.cell(r,2).fill = PatternFill("solid", fgColor="FFF0DE")
        ws.cell(r,2).number_format = "@"
        ws.cell(r,2).border = Border(bottom=Side(style="thin", color=COPPER))
    add_table(ws, "tblConfig", 5, 3, 2)
    for r, txt in [(11, "Use ISO dates (YYYY-MM-DD). The value is text; do not let Excel reformat it as a date."),
                   (13, "source_path must point to the invoice-grain CSV included in data/processed, not the original UCI line-item workbook."),
                   (15, "GBP is required: monetary thresholds are expressed in GBP. Other currencies are quarantined rather than combined."),
                   (17, "Baseline: transactions_baseline_2011_11.csv / 2011-11-30. Batch demonstration: transactions_full_2010_2011.csv / 2011-12-09."),
                   (19, "Fixed scoring thresholds and the full exception precedence are documented in docs/KPI_AND_SEGMENTATION_RULES.md."),
                   (21, "The four output queries must be installed manually. Updating these cells alone does not recalculate the saved customer snapshot.")]:
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=7)
        ws.cell(r,1,txt).font = Font(name="Aptos", size=11, color=INK)
        ws.cell(r,1).alignment = Alignment(wrap_text=True, vertical="center")
        ws.row_dimensions[r].height = 29


    ws = wb["Manual_Walkthrough"]
    title(ws, "MANUAL WALKTHROUGH | 12 REAL TRANSACTIONS", "Four customers, one isolated subset; source: UCI Online Retail. The benchmark as-of date is fixed independently of the dashboard.", "P")
    set_widths(ws, {"A":19, "B":16, "C":16, "D":16, "E":14, "F":16, "G":16, "H":16, "I":10, "J":10, "K":10, "L":12, "M":15, "N":16, "O":12, "P":14})
    ws["A4"] = "Benchmark as-of"
    ws["A4"].font = Font(bold=True, color=NAVY)
    ws["B4"] = datetime(2011,12,9)
    ws["B4"].number_format = "yyyy-mm-dd"
    ws["B4"].fill = PatternFill("solid", fgColor="FFF0DE")
    table_header(ws, 6, ["transaction_id", "customer_key", "purchase_date", "net_amount GBP", "return_flag", "currency"])
    keys = ["CUST-12346", "CUST-12359", "CUST-12605", "CUST-16446"]
    sample = full[(full.customer_key.isin(keys)) & (~full.txn_type.isin(["NON_MERCH_ONLY", "BAD_DEBT_ADJUSTMENT"])) & (pd.to_numeric(full.net_amount) != 0)].copy()
    if len(sample) != 12:
        raise ValueError("The real-data benchmark no longer has 12 eligible transactions.")
    for rownum, row in enumerate(sample.itertuples(index=False), 7):
        vals = [row.transaction_id, row.customer_key, datetime.strptime(row.purchase_date, "%Y-%m-%d"), float(row.net_amount), row.return_flag.lower() == "true", row.currency]
        for col, val in enumerate(vals, 1):
            ws.cell(rownum, col, clean_value(val))
            ws.cell(rownum, col).font = Font(name="Aptos", size=10, color=INK)
        ws.cell(rownum, 3).number_format = "yyyy-mm-dd"
        ws.cell(rownum, 4).number_format = MONEY
    ws["A21"] = "CUSTOMER CALCULATIONS | EXPECTED CODES ARE INDEPENDENT FIXTURES"
    ws["A21"].font = Font(name="Aptos", size=10, bold=True, color=COPPER)
    table_header(ws, 23, ["customer_key", "purchases", "returns", "last purchase", "recency days", "gross GBP", "returns GBP", "net GBP", "R", "F", "M", "RFM", "segment code", "expected code", "check"])
    sample_run = run_rfm_pipeline(sample, "2011-12-09", rules=rules)
    expected = {"CUST-12346":"SEG-07", "CUST-12359":"SEG-02", "CUST-12605":"SEG-08", "CUST-16446":"SEG-03"}
    bykey = sample_run.customer_features.set_index("customer_key").to_dict("index")
    for n, key in enumerate(keys, 24):
        v = bykey[key]
        if v["segment_code"] != expected[key]:
            raise ValueError(f"Hand benchmark mismatch for {key}.")
        ws.cell(n,1,key); ws.cell(n,14,expected[key])
        formulas = {
            "B": (f'=COUNTIFS($B$7:$B$18,$A{n},$E$7:$E$18,FALSE,$D$7:$D$18,">0")', int(v["valid_purchase_count"])),
            "C": (f'=COUNTIFS($B$7:$B$18,$A{n},$E$7:$E$18,TRUE,$D$7:$D$18,"<0")', int(v["return_txn_count"])),
            "D": (f'=IF(B{n}=0,"",MAXIFS($C$7:$C$18,$B$7:$B$18,$A{n},$E$7:$E$18,FALSE,$D$7:$D$18,">0"))', to_excel(datetime.strptime(v["last_valid_purchase_date"], "%Y-%m-%d")) if v["last_valid_purchase_date"] else None),
            "E": (f'=IF(B{n}=0,"",$B$4-D{n})', None if pd.isna(v["recency_days"]) else int(v["recency_days"])),
            "F": (f'=ROUND(SUMIFS($D$7:$D$18,$B$7:$B$18,$A{n},$E$7:$E$18,FALSE,$D$7:$D$18,">0"),2)', v["gross_monetary"]),
            "G": (f'=ROUND(SUMIFS($D$7:$D$18,$B$7:$B$18,$A{n},$E$7:$E$18,TRUE,$D$7:$D$18,"<0"),2)', v["return_monetary"]),
            "H": (f'=ROUND(F{n}+G{n},2)', v["net_monetary"]),
            "I": (f'=IF(B{n}=0,0,IF(E{n}<=14,5,IF(E{n}<=30,4,IF(E{n}<=90,3,IF(E{n}<=180,2,1)))))', int(v["r_score"])),
            "J": (f'=IF(B{n}=0,0,IF(B{n}>=8,5,IF(B{n}>=4,4,IF(B{n}>=3,3,IF(B{n}>=2,2,1)))))', int(v["f_score"])),
            "K": (f'=IF(B{n}=0,0,IF(H{n}>=2000,5,IF(H{n}>=1000,4,IF(H{n}>=500,3,IF(H{n}>=250,2,1)))))', int(v["m_score"])),
            "L": (f'=I{n}&J{n}&K{n}', v["rfm_code"]),
            "M": (f'=IF(B{n}=0,"SEG-08",IF(H{n}<=0,"SEG-07",IF(AND(I{n}>=4,J{n}>=4,K{n}>=4),"SEG-01",IF(AND(I{n}>=3,J{n}>=3,K{n}>=3),"SEG-02",IF(I{n}>=4,"SEG-03",IF(AND(I{n}<=2,OR(J{n}>=4,K{n}>=4)),"SEG-04",IF(I{n}=3,"SEG-05","SEG-06")))))))', v["segment_code"]),
            "O": (f'=IF(M{n}=N{n},"PASS","FAIL")', "PASS"),
        }
        for col, (formula, value) in formulas.items():
            add_formula(ws, f"{col}{n}", formula, value, caches)
        ws.cell(n,4).number_format = "yyyy-mm-dd"
        for col in (6,7,8): ws.cell(n,col).number_format = MONEY
        ws.cell(n,15).font = Font(name="Aptos", bold=True, color=GREEN)
    ws["A30"] = "Checks are fixed to the 12 displayed invoices; they do not recalculate from a later dashboard refresh."
    ws.merge_cells("A30:M31"); ws["A30"].alignment = Alignment(wrap_text=True, vertical="center"); ws["A30"].font = Font(italic=True, color=MUTED)
    ws.freeze_panes = "B7"

    ws = wb["customer_features"]
    title(ws, "CUSTOMER FEATURES", "One row per customer in the segmentation universe. Snapshot until RFM_CustomerFeatures is installed and refreshed.", "S")
    write_df(ws, run.customer_features, table_name="tblCustomerSnapshot")
    set_widths(ws, {"A":19,"B":15,"C":12,"D":21,"E":22,"F":22,"G":16,"H":19,"I":17,"J":19,"K":19,"L":19,"M":12,"N":12,"O":12,"P":14,"Q":15,"R":28,"S":33})

    ws = wb["segment_summary"]
    title(ws, "SEGMENT SUMMARY", "Saved snapshot. Formulas and charts reference customer_features; install Power Query before changing the data.", "N")
    set_widths(ws, {"A":15,"B":27,"C":14,"D":16,"E":15,"F":14,"G":16,"H":19,"I":19,"J":19,"K":16,"L":20,"M":34,"N":65})
    ws["A4"] = "Configured as-of"
    ws["A4"].font = Font(name="Aptos", size=10, bold=True, color=NAVY)
    add_formula(ws,"B4","=Inputs_Config!B6",run.as_of_date,caches)
    ws["H4"] = "Feature as-of"
    ws["H4"].font = Font(name="Aptos", size=10, bold=True, color=NAVY)
    feature_as_of = run.as_of_date if len(run.customer_features) else "NO CUSTOMER ROWS"
    add_formula(ws,"I4",'=IF(COUNTA(customer_features!$B$5:$B$20004)=0,"NO CUSTOMER ROWS",customer_features!B5)',feature_as_of,caches)
    ws["H5"] = "As-of check"
    ws["H5"].font = Font(name="Aptos", size=10, bold=True, color=NAVY)
    add_formula(ws,"I5",'=IF(I4=B4,"Dates match - source not verified","Mismatch - refresh queries")',"Dates match - source not verified" if len(run.customer_features) else "Mismatch - refresh queries",caches)
    ws.merge_cells("I5:L5")
    ws["I5"].font = Font(name="Aptos", size=10, bold=True, color=GREEN)
    ws["A5"] = "Capacity guard"
    ws["A5"].font = Font(name="Aptos", size=10, bold=True, color=NAVY)
    add_formula(ws,"B5",'=IF(COUNTA(customer_features!A20005:A1048576)>0,"CAPACITY EXCEEDED - DO NOT USE SUMMARY","Capacity OK - 20,000 customers")',"Capacity OK - 20,000 customers",caches)
    ws.merge_cells("B5:F5")
    ws["B5"].font = Font(name="Aptos", size=10, bold=True, color=GREEN)
    headers=["segment_code","segment_name","customers","customer_share","valid_purchases","returns","avg_recency_days","gross_GBP","returns_GBP","net_GBP","net_share","avg_net_per_customer","action_priority","rule_summary"]
    table_header(ws,7,headers)
    summaries = run.segment_summary.set_index("segment_code").to_dict("index")
    for rown, definition in enumerate(rules["segment_definitions_ordered"],8):
        code = definition["segment_code"]; s = summaries[code]
        for col,value in [(1,code),(2,definition["segment_name"]),(13,definition["action_priority"]),(14,definition["rule_summary"])]:
            ws.cell(rown,col,value).font = Font(name="Aptos", size=10, color=INK, bold=(col==1))
        q = "customer_features!$Q$5:$Q$20004"
        rec = "customer_features!$G$5:$G$20004"
        raw_rec = run.customer_features.loc[run.customer_features.segment_code==code,"recency_days"].dropna()
        rec_value = half_up(float(raw_rec.mean()),1) if len(raw_rec) else None
        count = s["customer_count"]
        total_n = len(run.customer_features)
        total_net = float(run.customer_features.net_monetary.sum())
        formula = {
            "C": (f'=COUNTIFS({q},$A{rown})',count),
            "D": (f'=IF(SUM($C$8:$C$15)=0,0,C{rown}/SUM($C$8:$C$15))',count/total_n if total_n else 0),
            "E": (f'=SUMIFS(customer_features!$H$5:$H$20004,{q},$A{rown})',s["valid_purchase_count"]),
            "F": (f'=SUMIFS(customer_features!$I$5:$I$20004,{q},$A{rown})',s["return_txn_count"]),
            "G": (f'=IFERROR(ROUND(AVERAGEIFS({rec},{q},$A{rown}),1),"")',rec_value),
            "H": (f'=ROUND(SUMIFS(customer_features!$J$5:$J$20004,{q},$A{rown}),2)',s["gross_monetary"]),
            "I": (f'=ROUND(SUMIFS(customer_features!$K$5:$K$20004,{q},$A{rown}),2)',s["return_monetary"]),
            "J": (f'=ROUND(SUMIFS(customer_features!$L$5:$L$20004,{q},$A{rown}),2)',s["net_monetary"]),
            "K": (f'=IF(SUM($J$8:$J$15)<=0,0,J{rown}/SUM($J$8:$J$15))',s["net_monetary"]/total_net if total_net>0 else 0),
            "L": (f'=IF(C{rown}=0,0,ROUND(J{rown}/C{rown},2))',half_up(Decimal(str(s["net_monetary"]))/count,2) if count else 0),
        }
        for col,(f,v) in formula.items(): add_formula(ws,f"{col}{rown}",f,v,caches)
        for col in "D K".split(): ws[f"{col}{rown}"].number_format=PCT
        for col in "H I J L".split(): ws[f"{col}{rown}"].number_format=MONEY
        ws.row_dimensions[rown].height=29
        ws[f"N{rown}"].alignment=Alignment(wrap_text=True,vertical="center")
    ws["A17"]="TOTAL"; ws["A17"].font=Font(bold=True,color=NAVY)
    for col in ("C","D","E","F","H","I","J","K"):
        value = {"C":len(run.customer_features),"D":1.0 if len(run.customer_features) else 0.0,"E":sum(s["valid_purchase_count"] for s in summaries.values()),"F":sum(s["return_txn_count"] for s in summaries.values()),"H":sum(s["gross_monetary"] for s in summaries.values()),"I":sum(s["return_monetary"] for s in summaries.values()),"J":total_net,"K":1.0 if total_net > 0 else 0.0}[col]
        add_formula(ws, f"{col}17", f'=SUM({col}8:{col}15)',round(value,2),caches)
        ws[f"{col}17"].font=Font(bold=True,color=NAVY)
        if col in ("H","I","J"): ws[f"{col}17"].number_format=MONEY
        if col in ("D","K"): ws[f"{col}17"].number_format=PCT
    ws["A19"]="NET SHARE CAN BE NEGATIVE; THE DENOMINATOR IS TOTAL NET WHEN POSITIVE."
    ws.merge_cells("A19:N19"); ws["A19"].font=Font(name="Aptos",size=9,italic=True,color=MUTED)
    categories = [x["segment_name"] for x in rules["segment_definitions_ordered"]]
    chart(ws,3,"Customers by segment",COPPER,"A21",categories,[summaries[x["segment_code"]]["customer_count"] for x in rules["segment_definitions_ordered"]],"#,##0")
    chart(ws,10,"Net merchandise by segment | GBP",BLUE,"H21",categories,[summaries[x["segment_code"]]["net_monetary"] for x in rules["segment_definitions_ordered"]],"#,##0.00")
    ws.freeze_panes="C8"
    ws.sheet_view.zoomScale=75

    ws=wb["exceptions"]
    title(ws,"EXCEPTIONS | QUARANTINE", "One primary reason per input row, in precedence order. Raw amount is preserved as escaped text; no conflicting duplicates are auto-deleted.","K")
    write_df(ws,run.exceptions,table_name="tblExceptionSnapshot")
    set_widths(ws,{"A":15,"B":21,"C":19,"D":18,"E":18,"F":19,"G":14,"H":15,"I":30,"J":27,"K":24})

    ws=wb["reconciliation"]
    title(ws,"RECONCILIATION", "Snapshot checks are computed from parsed GBP values; unparseable amounts and other currencies remain visible in currency_audit.","I")
    write_df(ws,run.reconciliation,table_name="tblReconciliationSnapshot")
    set_widths(ws,{"A":16,"B":49,"C":15,"D":30,"E":20,"F":35,"G":20,"H":20,"I":16})
    ws["A14"]="LIVE WORKBOOK OUTPUT CHECKS"; ws["A14"].font=Font(name="Aptos",bold=True,color=COPPER)
    for rown, label, formula in [(15,"REC-08 | Summary net minus customer net",'=ROUND(SUM(segment_summary!J8:J15)-SUM(customer_features!L5:L20004),2)'),
                                  (16,"REC-09 | Summary customer count minus populated customer rows",'=SUM(segment_summary!C8:C15)-COUNTA(customer_features!A5:A20004)'),
                                  (17,"REC-10 | Customer rows beyond supported range",'=COUNTA(customer_features!A20005:A1048576)')]:
        ws.merge_cells(start_row=rown,start_column=1,end_row=rown,end_column=6)
        ws.cell(rown,1,label).font=Font(name="Aptos",size=10,color=INK)
        add_formula(ws,f"H{rown}",formula,0,caches)
        add_formula(ws,f"I{rown}",f'=IF(H{rown}=0,"PASS","FAIL")',"PASS",caches)
        ws[f"I{rown}"].font=Font(name="Aptos",bold=True,color=GREEN)
    ws.merge_cells("A20:I21")
    ws["A20"]="REC-01 through REC-07 refresh only after the RFM_Reconciliation query is installed. REC-08 through REC-10 are Excel formulas. See the independent audit report for the saved snapshot."
    ws["A20"].alignment=Alignment(wrap_text=True,vertical="center"); ws["A20"].font=Font(color=MUTED,italic=True)

    ws=wb["currency_audit"]
    title(ws,"CURRENCY ISOLATION", "Amounts are shown separately by original currency; missing currency and unparseable amounts are never treated as GBP.","I")
    write_df(ws,run.currency_isolation_summary,table_name="tblCurrencySnapshot")
    set_widths(ws,{"A":19,"B":23,"C":16,"D":17,"E":18,"F":25,"G":23,"H":23,"I":25})

    wb.active=wb.sheetnames.index("segment_summary")
    output.parent.mkdir(parents=True,exist_ok=True)
    wb.save(output)
    patch_formula_caches(output,caches,wb.sheetnames)

    check_f=load_workbook(output,data_only=False,read_only=True)
    check_v=load_workbook(output,data_only=True,read_only=True)
    assert check_f["segment_summary"]["C8"].value.startswith("=COUNTIFS(")
    assert check_v["segment_summary"]["C8"].value == summaries["SEG-01"]["customer_count"]
    assert check_v["reconciliation"]["I15"].value == "PASS"
    assert all(check_v["Manual_Walkthrough"][f"O{r}"].value == "PASS" for r in range(24,28))
    check_f.close(); check_v.close()
    print(f"Built {output} with {len(run.customer_features):,} customers and {len(run.exceptions):,} exceptions.")
    print(f"Formula caches inserted: {sum(map(len,caches.values()))}; native Excel refresh remains unverified.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build an Excel RFM snapshot; Power Query is not installed automatically.")
    parser.add_argument("--input", type=Path, help="Invoice-grain CSV; default: bundled baseline.")
    parser.add_argument("--as-of", help="As-of date in YYYY-MM-DD; default: rules configuration.")
    parser.add_argument("--output", type=Path, help="Destination XLSX; default: workbook/excel_rfm.xlsx.")
    parser.add_argument("--force", action="store_true", help="Explicitly replace an existing output workbook.")
    args = parser.parse_args()
    build(args.input, args.as_of, args.output, args.force)
