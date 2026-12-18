# ruff: noqa: E501
"""Fictional client onboarding package (development/staging fixtures, never production).

    python -m app.onboarding_kit <output-dir>

Writes everything needed to onboard a completely new fictional project, "Liqeni Apartments"
(code LAK), through the Project Import Center: the inventory template, a filled workbook,
facade render, detailed illustrative floor plans and apartment plans (SVG + PDF), an asset
mapping manifest, DOCX contract templates, a technical PDF and import instructions. Every
drawing is labelled as a staging illustration and carries no dimensions.
"""

from __future__ import annotations

import sys
from pathlib import Path

from app import staging_art as art
from app.modules.design import pdf
from app.modules.design.assets import inspect_file
from app.modules.onboarding import inventory, templates, xlsx
from app.modules.reporting.exporters import to_pdf

CODE = "LAK"
NAME_SQ = "Apartamentet Liqeni (fiktive)"
NAME_EN = "Liqeni Apartments (fictional)"
FLOORS = (1, 2, 3)
TYPES = (
    ("1+1", "52.40", "61.80", "60.00"),
    ("2+1", "78.10", "92.30", "90.00"),
    ("2+1", "80.50", "94.60", "92.50"),
    ("3+1", "104.20", "121.90", "118.00"),
)


TEMPLATE_LINES = [
    "Shitësi: {{ company.name }}",
    "Blerësi: {{ customer.full_name }}, ID {{ customer.id_number }}, {{ customer.address }}",
    "Prona: {{ project.name }}, objekti {{ building.code }}, hyrja {{ entrance.code }}, kati {{ floor.level }}, njësia {{ unit.code }} ({{ unit.type }})",
    "Sipërfaqja kontraktuale: {{ unit.contract_area }} m²",
    "Çmimi i negociuar: {{ agreement.price_per_m2 }} {{ agreement.currency }}/m² — totali {{ agreement.total }} {{ agreement.currency }}",
    "Mënyra e pagesës: {{ agreement.payment_method }}",
    "Grafiku i pagesave: {{ agreement.installments }}",
    "Nr. kontrate {{ contract.number }} · Rep. {{ contract.rep }} · Kol. {{ contract.kol }} · Data {{ contract.date }} · Noteri {{ contract.notary }}",
    "DOKUMENT FIKTIV — vetëm për mjedisin demonstrues.",
]
TEMPLATE_TITLES = (
    ("reservation_sq", "MARRËVESHJE REZERVIMI (shabllon fiktiv)"),
    ("promise_sq", "KONTRATË PREMTIMI SHITJEJE (shabllon fiktiv)"),
    ("final_sq", "KONTRATË SHITJEJE PËRFUNDIMTARE (shabllon fiktiv)"),
    ("revocation_sq", "MARRËVESHJE REVOKIMI (shabllon fiktiv)"),
    ("amendment_sq", "SHTOJCË KONTRATE (shabllon fiktiv)"),
    ("clearing_sq", "MARRËVESHJE KOMPENSIMI (shabllon fiktiv)"),
)


def _units() -> list[tuple[int, str, str, str, str, str]]:
    return [
        (lv, f"A-{lv}0{n}", t, net, gross, contract)
        for lv in FLOORS
        for n, (t, net, gross, contract) in enumerate(TYPES, start=1)
    ]


def workbook() -> bytes:
    sheets = inventory.template_rows(sample=False)
    data = {
        "Projects": [
            [
                CODE,
                NAME_SQ,
                NAME_EN,
                "Tirana",
                "Rruga e Liqenit (adresë fiktive)",
                "41.3150",
                "19.8210",
                "PLANNING",
            ]
        ],
        "Buildings": [[CODE, "A", "Objekti A", "Building A"]],
        "Entrances": [[CODE, "A", "01"]],
        "Floors": [[CODE, "A", str(lv), f"Kati {lv}", f"Floor {lv}"] for lv in FLOORS],
        "Units": [
            [
                CODE,
                "A",
                "01",
                str(lv),
                code,
                "APARTMENT",
                t,
                net,
                gross,
                contract,
                ("S", "N", "E", "W")[i % 4],
                "EUR",
                "PER_M2",
                ("1350.00", "1420.00", "1480.00")[lv - 1],
                "",
                "AVAILABLE",
                "Fictional unit",
            ]
            for i, (lv, code, t, net, gross, contract) in enumerate(_units())
        ],
    }
    out = []
    for name, rows, headers in sheets:
        out.append((name, rows + data.get(name, []), headers))
    return xlsx.write_xlsx(out)


def build(out: Path) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    (out / "architecture").mkdir(exist_ok=True)
    (out / "templates").mkdir(exist_ok=True)
    written: list[Path] = []

    def put(rel: str, data: bytes) -> None:
        p = out / rel
        p.write_bytes(data)
        written.append(p)

    put("inventory-template.xlsx", xlsx.write_xlsx(inventory.template_rows(sample=False)))
    put("inventory-sample-template.xlsx", xlsx.write_xlsx(inventory.template_rows(sample=True)))
    put(f"inventory-{CODE.lower()}.xlsx", workbook())

    pal = art.Palette(
        "#e2eef3", "#c8d3bf", "#f3efe7", "#d7cfc0", "#4b6f86", "#55606b", "#2f6d8f", "#4f7a52"
    )
    facade, _polys, _w, _h = art.facade(list(FLOORS), pal, width=480)
    put("architecture/Building_A_Facade_South.svg", inspect_file(facade)[0])
    manifest = [
        "filename,kind,building_code,entrance_code,floor_level,unit_code",
        "Building_A_Facade_South.svg,RENDER,A,,,",
    ]
    for lv in FLOORS:
        specs = [
            art.UnitSpec(code, code, t, "APARTMENT", "01")
            for flv, code, t, *_r in _units()
            if flv == lv
        ]
        title = f"{NAME_EN} · A · Floor {lv}"
        svg = inspect_file(art.floor_plan(specs, pal, title)[0])[0]
        meta = pdf.PdfMeta(
            NAME_SQ,
            [
                f"Objekti / Building A · Hyrja / Entrance 01 · Kati / Floor {lv}",
                "Versioni / Version 1",
            ],
            "Fictional onboarding fixture",
            illustrative=True,
        )
        put(f"architecture/Building_A_Entrance_01_Floor_0{lv}.svg", svg)
        put(f"architecture/Building_A_Entrance_01_Floor_0{lv}.pdf", pdf.svg_to_pdf(svg, meta))
        manifest.append(f"Building_A_Entrance_01_Floor_0{lv}.svg,FLOOR_PLAN_SVG,A,01,{lv},")
        manifest.append(f"Building_A_Entrance_01_Floor_0{lv}.pdf,ATTACHMENT,A,01,{lv},")
        for s in specs:
            unit_svg = inspect_file(art.unit_plan(s, pal, f"{NAME_EN} · {s.code}"))[0]
            umeta = pdf.PdfMeta(
                f"{NAME_SQ} · {s.code}",
                [f"Building A · Entrance 01 · Floor {lv} · Unit {s.code}", "Version 1"],
                "Fictional onboarding fixture",
                illustrative=True,
            )
            put(f"architecture/{s.code}.svg", unit_svg)
            put(f"architecture/{s.code}.pdf", pdf.svg_to_pdf(unit_svg, umeta))
            manifest.append(f"{s.code}.svg,UNIT_PLAN,A,01,{lv},{s.code}")
    put("asset-mapping.csv", ("\n".join(manifest) + "\n").encode())

    for code, title in TEMPLATE_TITLES:
        put(f"templates/{code}.docx", templates.sample_docx(title, TEMPLATE_LINES))

    columns = [{"key": k, "label": k.title(), "type": "text"} for k in ("item", "value")]
    rows = [
        {
            "item": "Structure",
            "value": "Fictional reinforced-concrete frame (demo text, not a specification)",
        },
        {"item": "Facade", "value": "Fictional ventilated facade (demo text)"},
        {"item": "Energy", "value": "Fictional — to be replaced by the architect's documentation"},
        {
            "item": "Status",
            "value": "FICTIONAL DEMO DOCUMENT — NOT A VERIFIED TECHNICAL SPECIFICATION",
        },
    ]
    put(
        "technical-specification-demo.pdf",
        to_pdf("Technical specification (fictional)", NAME_EN, columns, rows, None),
    )
    return written


if __name__ == "__main__":
    target = Path(sys.argv[1] if len(sys.argv) > 1 else "onboarding-sample")
    for p in build(target):
        print(p)
