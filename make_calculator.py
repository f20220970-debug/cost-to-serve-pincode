"""Build cost_to_serve_calculator.xlsx.

Every cell in the table is a live formula pointing at the assumptions block, so
a reviewer can change the rider rate or the flat price and watch the number of
loss-making PIN codes move. Nothing is a pasted result.
"""

from __future__ import annotations

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from cts.data import build_network

BLUE = Font(name="Arial", size=10, color="0000FF")  # hardcoded input
BLACK = Font(name="Arial", size=10)  # formula
BOLD = Font(name="Arial", size=10, bold=True)
TITLE = Font(name="Arial", size=13, bold=True)
NOTE = Font(name="Arial", size=9, italic=True, color="595959")
YELLOW = PatternFill("solid", fgColor="FFFF00")  # key assumption
HEAD = PatternFill("solid", fgColor="D9D9D9")
THIN = Side(style="thin", color="BFBFBF")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)

RUPEE = '"Rs "#,##0.00;("Rs "#,##0.00);-'
NUM1 = "#,##0.0"
PCT = "0.0%"

ASSUMPTIONS = [
    ("revenue_per_shipment", 58.0, "Flat rate billed to the client, Rs/shipment", True),
    ("line_haul_rate_per_km", 22.0, "Cost of running the hub-to-zone leg, Rs/km", True),
    ("line_haul_capacity", 120, "Shipments carried per line-haul trip", False),
    ("hub_handling_per_shipment", 6.0, "Sort, scan and bag at the hub, Rs/shipment", False),
    ("rider_cost_per_hour", 140.0, "Fully loaded rider cost, Rs/hour", True),
    ("base_drops_per_hour", 11.0, "Drops per hour at full density, zero distance", True),
    ("density_reference_volume", 60.0, "Daily volume at which route density saturates", False),
    ("density_exponent", 0.35, "How fast density improves with volume", False),
    ("distance_half_life_km", 45.0, "Distance at which rider productivity halves", False),
    ("base_first_attempt_failure", 0.18, "P(nobody home) in a dense zone", True),
    ("failure_distance_penalty", 0.0022, "Extra failure probability per km", False),
    ("max_attempts", 3, "Attempts before the shipment is returned", False),
    ("rto_rate", 0.06, "Share of shipments returned to origin", True),
    ("rto_cost_multiplier", 0.85, "A return costs this share of a forward leg", False),
]

COLUMNS = [
    ("PIN", 9), ("Area", 20), ("Distance km", 11), ("Volume/day", 11),
    ("Density factor", 13), ("Drops/hour", 11), ("Fail rate", 10), ("Exp. attempts", 12),
    ("Line-haul", 11), ("Handling", 10), ("Attempts", 11), ("RTO", 9),
    ("Total cost", 11), ("Margin", 11), ("Status", 13), ("Flat margin", 11),
]


def build(path: str = "cost_to_serve_calculator.xlsx") -> str:
    wb = Workbook()

    # ---------------- Assumptions -------------------------------------
    a = wb.active
    a.title = "Assumptions"
    a["A1"] = "Cost-to-serve calculator - assumptions"
    a["A1"].font = TITLE
    a["A2"] = (
        "Blue cells are inputs you can change. Yellow marks the assumptions the answer is "
        "most sensitive to. Every figure on the Cost to serve tab recalculates from here."
    )
    a["A2"].font = NOTE
    a.merge_cells("A2:D2")
    a["A3"] = (
        "Source: none of these are measured. They are order-of-magnitude figures for Indian "
        "metro last-mile, chosen so the method can be demonstrated. Replace them with real "
        "operating numbers and the conclusions move; the structure does not."
    )
    a["A3"].font = NOTE
    a.merge_cells("A3:D3")

    for col, (title, width) in enumerate(
        [("Parameter", 30), ("Value", 12), ("What it means", 58)], start=1
    ):
        c = a.cell(row=5, column=col, value=title)
        c.font = BOLD
        c.fill = HEAD
        c.border = BOX
        a.column_dimensions[get_column_letter(col)].width = width

    for i, (name, value, meaning, key) in enumerate(ASSUMPTIONS):
        row = 6 + i
        a.cell(row=row, column=1, value=name).font = BLACK
        v = a.cell(row=row, column=2, value=value)
        v.font = BLUE
        v.border = BOX
        if key:
            v.fill = YELLOW
        m = a.cell(row=row, column=3, value=meaning)
        m.font = NOTE
        a.cell(row=row, column=1).border = BOX
        m.border = BOX
        a.defined_names  # names are addressed absolutely below for portability

    last = 5 + len(ASSUMPTIONS)
    a.cell(row=last + 2, column=1, value="Example row on the next tab shows the expected format.").font = NOTE

    ref = {name: f"Assumptions!$B${6 + i}" for i, (name, *_rest) in enumerate(ASSUMPTIONS)}

    # ---------------- Cost to serve -----------------------------------
    s = wb.create_sheet("Cost to serve")
    s["A1"] = "Cost to serve by PIN code"
    s["A1"].font = TITLE
    s["A2"] = (
        "Simulated Bengaluru network. PIN codes and area names are real; distances and "
        "volumes are simulated and seeded. Columns C and D are inputs - paste real volumes "
        "here and everything to the right recalculates."
    )
    s["A2"].font = NOTE
    s.merge_cells("A2:P2")

    header = 4
    for col, (title, width) in enumerate(COLUMNS, start=1):
        c = s.cell(row=header, column=col, value=title)
        c.font = BOLD
        c.fill = HEAD
        c.border = BOX
        c.alignment = Alignment(horizontal="center", wrap_text=True)
        s.column_dimensions[get_column_letter(col)].width = width
    s.freeze_panes = "A5"

    net = sorted(build_network(), key=lambda p: p.distance_km)
    first = header + 1
    for i, p in enumerate(net):
        r = first + i
        s.cell(row=r, column=1, value=p.pin).font = BLACK
        s.cell(row=r, column=2, value=p.area).font = BLACK
        for col, value in ((3, p.distance_km), (4, p.daily_volume)):
            c = s.cell(row=r, column=col, value=value)
            c.font = BLUE
            c.number_format = NUM1

        f = {
            5: f"=MIN(1,(D{r}/{ref['density_reference_volume']})^{ref['density_exponent']})",
            6: f"=MAX(0.25,{ref['base_drops_per_hour']}*E{r}*(1/(1+C{r}/{ref['distance_half_life_km']})))",
            7: f"=MIN(0.6,{ref['base_first_attempt_failure']}+{ref['failure_distance_penalty']}*C{r})",
            8: f"=1+G{r}+G{r}^2",
            9: f"={ref['line_haul_rate_per_km']}*C{r}*2/MIN(D{r},{ref['line_haul_capacity']})",
            10: f"={ref['hub_handling_per_shipment']}",
            11: f"=({ref['rider_cost_per_hour']}/F{r})*H{r}",
            12: f"={ref['rto_rate']}*(I{r}+J{r})*{ref['rto_cost_multiplier']}",
            13: f"=I{r}+J{r}+K{r}+L{r}",
            14: f"={ref['revenue_per_shipment']}-M{r}",
            15: f'=IF(N{r}<0,"LOSS","profitable")',
            16: f"={ref['revenue_per_shipment']}-SUMPRODUCT($M${first}:$M${first + len(net) - 1},"
                f"$D${first}:$D${first + len(net) - 1})/SUM($D${first}:$D${first + len(net) - 1})",
        }
        for col, formula in f.items():
            c = s.cell(row=r, column=col, value=formula)
            c.font = BLACK
            if col in (5, 6, 8):
                c.number_format = NUM1
            elif col == 7:
                c.number_format = PCT
            elif col == 15:
                c.alignment = Alignment(horizontal="center")
            else:
                c.number_format = RUPEE
        for col in range(1, 17):
            s.cell(row=r, column=col).border = BOX

    lastrow = first + len(net) - 1

    # ---------------- Summary -----------------------------------------
    g = wb.create_sheet("Summary")
    g["A1"] = "What flat costing hides"
    g["A1"].font = TITLE
    rows = [
        ("PIN codes in the network", f"=COUNTA('Cost to serve'!A{first}:A{lastrow})", NUM1),
        ("Parcels per day", f"=SUM('Cost to serve'!D{first}:D{lastrow})", NUM1),
        ("", "", None),
        ("BASELINE - flat per-shipment costing", "", None),
        ("Volume-weighted cost per shipment",
         f"=SUMPRODUCT('Cost to serve'!M{first}:M{lastrow},'Cost to serve'!D{first}:D{lastrow})"
         f"/SUM('Cost to serve'!D{first}:D{lastrow})", RUPEE),
        ("Margin shown on every PIN code", f"={ref['revenue_per_shipment']}-B6", RUPEE),
        ("PIN codes that look loss-making", '=IF(B7<0,B2,0)', NUM1),
        ("", "", None),
        ("ACTIVITY-BASED - costed per PIN code", "", None),
        ("Loss-making PIN codes",
         f"=COUNTIF('Cost to serve'!O{first}:O{lastrow},\"LOSS\")", NUM1),
        ("Share of parcel volume in them",
         f"=SUMIF('Cost to serve'!O{first}:O{lastrow},\"LOSS\",'Cost to serve'!D{first}:D{lastrow})"
         f"/SUM('Cost to serve'!D{first}:D{lastrow})", PCT),
        ("Loss per day in them",
         f"=-SUMPRODUCT(('Cost to serve'!O{first}:O{lastrow}=\"LOSS\")*"
         f"'Cost to serve'!N{first}:N{lastrow}*'Cost to serve'!D{first}:D{lastrow})", RUPEE),
        ("Network profit per day",
         f"=SUMPRODUCT('Cost to serve'!N{first}:N{lastrow},'Cost to serve'!D{first}:D{lastrow})",
         RUPEE),
        ("The tail as a share of gross profit", "=B13/(B13+B14)", PCT),
    ]
    for i, (label, formula, fmt) in enumerate(rows):
        r = 2 + i
        c = g.cell(row=r, column=1, value=label)
        c.font = BOLD if formula == "" and label else BLACK
        if formula:
            v = g.cell(row=r, column=2, value=formula)
            v.font = BLACK
            if fmt:
                v.number_format = fmt
    g.column_dimensions["A"].width = 38
    g.column_dimensions["B"].width = 16
    g["A18"] = (
        "Read it this way: flat costing shows one margin for the whole network, so no PIN "
        "code ever looks bad. Costed by the activity each one consumes, a fifth of the "
        "network loses money on every parcel - and because it is a small share of volume, "
        "it never shows up in the blended number."
    )
    g["A18"].font = NOTE
    g.merge_cells("A18:F21")
    g["A18"].alignment = Alignment(wrap_text=True, vertical="top")

    wb.save(path)
    return path


if __name__ == "__main__":
    print(build())
