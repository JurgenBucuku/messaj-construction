# Workbook rows and fixtures are kept on one line for readability.
# ruff: noqa: E501
"""Project Import Center: inventory import, asset mapping, CAD/video uploads, PDF plans,
ERP explorer permissions, contract templates and readiness."""

import io
import uuid
import zipfile
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import staging_art as art
from app.core.rbac import Role
from app.models.catalog import Building, Entrance, Floor, Project, Unit, UnitStatus
from app.models.sales import Contract, PaymentMethod
from app.modules.onboarding import templates, xlsx
from app.modules.onboarding.inventory import SHEETS
from app.modules.sales import service as sales

from .factories import make_world
from .test_portal_requests import API, _h

pytestmark = pytest.mark.db


def _book(**sheets: list[list[str]]) -> bytes:
    out = []
    for name, rows in sheets.items():
        out.append((name, [[c for c, _r, _d in SHEETS[name]], *rows], [0]))
    return xlsx.write_xlsx(out)


def _upload(client: TestClient, user: object, data: bytes, name: str = "inv.xlsx") -> object:
    return client.post(
        f"{API}/imports/inventory",
        files={"file": (name, data, "application/octet-stream")},
        headers=_h(user),  # type: ignore[arg-type]
    )


NEW_BOOK = dict(
    Projects=[
        ["NEW1", "Projekti i Ri", "New Project", "Tirana", "Rruga 1", "41.3", "19.8", "PLANNING"]
    ],
    Buildings=[["NEW1", "A", "Objekti A", "Building A"]],
    Entrances=[["NEW1", "A", "01"]],
    Floors=[["NEW1", "A", "1", "", ""], ["NEW1", "A", "2", "", ""]],
    Units=[
        # 1333.33 x 96.25 = 128333.0125 -> 128333.01 (rounding warning)
        [
            "NEW1",
            "A",
            "01",
            "1",
            "A-101",
            "APARTMENT",
            "2+1",
            "84.2",
            "98.5",
            "96.25",
            "S",
            "EUR",
            "PER_M2",
            "1333.33",
            "",
            "AVAILABLE",
            "fictional",
        ],
        [
            "NEW1",
            "A",
            "01",
            "1",
            "A-102",
            "APARTMENT",
            "1+1",
            "52.10",
            "61.30",
            "",
            "N",
            "",
            "FIXED",
            "",
            "88900",
            "",
            "",
        ],
        [
            "NEW1",
            "A",
            "01",
            "2",
            "P-01",
            "PARKING",
            "",
            "12",
            "12.5",
            "",
            "",
            "",
            "",
            "",
            "",
            "BLOCKED",
            "",
        ],
    ],
)


def test_inventory_template_dry_run_apply_and_idempotent_reimport(
    client: TestClient, db: Session
) -> None:
    users = make_world(db)["users"]
    manager = users[Role.SALES_MANAGER]  # type: ignore[index]
    architect = users[Role.ARCHITECT]  # type: ignore[index]
    tpl = client.get(f"{API}/imports/template.xlsx?sample=true", headers=_h(manager))
    assert tpl.status_code == 200
    sheets = xlsx.read_xlsx(tpl.content, 1000)
    assert {
        "Instructions",
        "Projects",
        "Buildings",
        "Entrances",
        "Floors",
        "Units",
        "Asset Mapping",
    } <= set(sheets)

    data = _book(**NEW_BOOK)
    assert _upload(client, users[Role.SALES_AGENT], data).status_code == 403  # agents do not import
    # The architect imports the inventory workbook too (inventory:import), e.g. the client's files.
    by_architect = _upload(client, architect, data)
    assert by_architect.status_code == 201, by_architect.text
    assert (
        client.post(
            f"{API}/imports/{by_architect.json()['id']}/cancel", headers=_h(architect)
        ).status_code
        == 200
    )
    r = _upload(client, manager, data)
    assert r.status_code == 201, r.text
    batch = r.json()
    assert batch["status"] == "VALIDATED" and batch["summary"]["errors"] == 0
    assert batch["summary"]["units"]["create"] == 3
    assert any(i["code"] == "rounded" for i in batch["issues"])
    # Dry run: nothing written yet.
    assert db.scalar(select(Project).where(Project.code == "NEW1")) is None

    r = client.post(f"{API}/imports/{batch['id']}/apply", headers=_h(manager))
    assert r.status_code == 200, r.text
    project = db.scalar(select(Project).where(Project.code == "NEW1"))
    assert project is not None and project.is_published is False  # drafts until CMS publication
    units = {
        u.code: u
        for u in db.scalars(select(Unit).join(Building).where(Building.project_id == project.id))
    }
    assert set(units) == {"A-101", "A-102", "P-01"}
    assert units["A-101"].list_price == Decimal("128333.01")
    assert units["A-101"].net_area == Decimal("84.20") and units["A-101"].contract_area == Decimal(
        "96.25"
    )
    assert units["P-01"].status == UnitStatus.BLOCKED
    assert client.post(f"{API}/imports/{batch['id']}/apply", headers=_h(manager)).status_code == 409

    # Same workbook again: everything unchanged, no duplicates.
    again = _upload(client, manager, data).json()
    assert again["summary"]["units"] == {"create": 0, "update": 0, "unchanged": 3}
    assert again["summary"]["same_file_applied_before"] == batch["id"]
    assert client.post(f"{API}/imports/{again['id']}/apply", headers=_h(manager)).status_code == 200
    assert (
        db.scalar(
            select(func.count())
            .select_from(Unit)
            .join(Building)
            .where(Building.project_id == project.id)
        )
        == 3
    )

    # Cancel is safe and final.
    third = _upload(client, manager, data).json()
    assert (
        client.post(f"{API}/imports/{third['id']}/cancel", headers=_h(manager)).json()["status"]
        == "CANCELLED"
    )
    assert client.post(f"{API}/imports/{third['id']}/apply", headers=_h(manager)).status_code == 409

    # Re-import: the stored file of the cancelled (or applied) batch is validated again as a new
    # batch against today's inventory; nothing is written until that one is confirmed.
    redo = client.post(f"{API}/imports/{third['id']}/reimport", headers=_h(manager))
    assert redo.status_code == 201, redo.text
    redo_batch = redo.json()
    assert redo_batch["id"] != third["id"] and redo_batch["status"] == "VALIDATED"
    assert redo_batch["filename"] == "inv.xlsx"
    assert redo_batch["summary"]["units"] == {"create": 0, "update": 0, "unchanged": 3}
    assert (
        client.post(f"{API}/imports/{redo_batch['id']}/cancel", headers=_h(manager)).status_code
        == 200
    )
    assert (
        client.post(f"{API}/imports/{uuid.uuid4()}/reimport", headers=_h(manager)).status_code
        == 404
    )
    assert (
        client.post(
            f"{API}/imports/{third['id']}/reimport", headers=_h(users[Role.SALES_AGENT])
        ).status_code
        == 403
    )
    # A corrected floor name in the workbook renames the existing floor; a blank one does not.
    renamed_book = _book(
        **{
            **NEW_BOOK,
            "Floors": [
                ["NEW1", "A", "1", "Kati përdhe'", "Ground floor'"],
                ["NEW1", "A", "2", "", ""],
            ],
        }
    )
    rename = _upload(client, manager, renamed_book).json()
    assert rename["summary"]["floors"] == {"create": 0, "update": 1, "unchanged": 1}
    assert (
        client.post(f"{API}/imports/{rename['id']}/apply", headers=_h(manager)).status_code == 200
    )
    db.expire_all()
    labels = {
        f.level: f.label
        for f in db.scalars(select(Floor).join(Building).where(Building.project_id == project.id))
    }
    assert (
        labels[1] == {"sq": "Kati përdhe'", "en": "Ground floor'"} and labels[2]["sq"] == "Kati 2"
    )
    history = client.get(f"{API}/imports", headers=_h(manager)).json()
    assert {h["status"] for h in history} == {"APPLIED", "CANCELLED"}
    report = client.get(f"{API}/imports/{batch['id']}/report.csv", headers=_h(manager))
    assert report.status_code == 200 and b"rounded" in report.content


def test_inventory_validation_protects_sold_units_and_rejects_bad_rows(
    client: TestClient, db: Session
) -> None:
    world = make_world(db)
    manager = world["users"][Role.SALES_MANAGER]  # type: ignore[index]
    unit: Unit = world["unit"]  # type: ignore[assignment]
    unit.status = UnitStatus.SOLD
    db.commit()
    data = _book(
        Units=[
            [
                "TST",
                "B1",
                "",
                "1",
                "A-1.01",
                "APARTMENT",
                "",
                "70",
                "90",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
            ],  # sold: locked
            [
                "TST",
                "B1",
                "",
                "1",
                "A-1.02",
                "APARTMENT",
                "",
                "70",
                "82",
                "",
                "",
                "",
                "",
                "",
                "",
                "RESERVED",
                "",
            ],
            [
                "TST",
                "B1",
                "",
                "1",
                "A-1.03",
                "APARTMENT",
                "",
                "70.123",
                "82",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
            ],
            [
                "TST",
                "B1",
                "",
                "1",
                "A-1.04",
                "APARTMENT",
                "",
                "70",
                "82",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
            ],
            [
                "TST",
                "B1",
                "",
                "1",
                "A-1.04",
                "APARTMENT",
                "",
                "70",
                "82",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
            ],
            [
                "TST",
                "B1",
                "",
                "9",
                "A-9.01",
                "APARTMENT",
                "",
                "70",
                "82",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
            ],
            [
                "TST",
                "B1",
                "",
                "1",
                "A-1.05",
                "VILLA",
                "",
                "70",
                "82",
                "",
                "",
                "",
                "PER_M2",
                "",
                "",
                "",
                "",
            ],
        ]
    )
    batch = _upload(client, manager, data).json()
    codes = {(i["row"], i["code"]) for i in batch["issues"] if i["level"] == "error"}
    assert (2, "locked_unit") in codes
    assert (3, "status_requires_migration") in codes
    assert (4, "too_precise") in codes
    assert (6, "duplicate") in codes
    assert (7, "unknown_parent") in codes
    assert (8, "invalid_enum") in codes and (8, "required") in codes  # type + missing price
    assert client.post(f"{API}/imports/{batch['id']}/apply", headers=_h(manager)).status_code == 409
    db.refresh(unit)
    assert unit.gross_area == Decimal("82.00") and unit.status == UnitStatus.SOLD

    # CSV with units only, for an existing building and floor.
    csv_data = (
        ",".join(c for c, _r, _d in SHEETS["Units"]) + "\nTST,B1,,1,A-1.10,STORAGE,,4.5,5,,,,,,,,\n"
    ).encode()
    r = _upload(client, manager, csv_data, "units.csv").json()
    assert r["summary"]["units"]["create"] == 1 and r["summary"]["errors"] == 0


def test_asset_mapping_suggestions_and_manifest(client: TestClient, db: Session) -> None:
    world = make_world(db)
    architect = world["users"][Role.ARCHITECT]  # type: ignore[index]
    project: Project = world["project"]  # type: ignore[assignment]
    b1 = db.scalar(select(Building).where(Building.project_id == project.id))
    assert b1 is not None
    db.add(Entrance(building_id=b1.id, code="01"))
    db.commit()
    names = [
        "Building_B1_Facade_North.png",
        "Building_B1_Entrance_01_Floor_01.svg",
        "Building_B1_Entrance_01_Floor_01.pdf",
        "A-1.01.svg",
        "A-1.01.pdf",
        "Building_ZZ_Facade.png",
        "setup.exe",
    ]
    r = client.post(
        f"{API}/projects/{project.id}/assets/suggest",
        json={"filenames": names},
        headers=_h(architect),
    )
    assert r.status_code == 200, r.text
    got = {x["filename"]: x for x in r.json()}
    assert (
        got["Building_B1_Facade_North.png"]["kind"] == "RENDER"
        and got["Building_B1_Facade_North.png"]["status"] == "matched"
    )
    assert got["Building_B1_Entrance_01_Floor_01.svg"]["kind"] == "FLOOR_PLAN_SVG"
    assert got["Building_B1_Entrance_01_Floor_01.svg"]["floor_level"] == 1
    assert got["Building_B1_Entrance_01_Floor_01.pdf"]["kind"] == "ATTACHMENT"
    assert got["A-1.01.svg"]["kind"] == "UNIT_PLAN" and got["A-1.01.svg"]["status"] == "matched"
    assert got["Building_ZZ_Facade.png"]["status"] == "unmatched"
    assert got["setup.exe"]["status"] == "invalid"

    # A second building with the same unit code makes the unit plan ambiguous.
    b2 = Building(project_id=project.id, code="B2", name={"sq": "B2"})
    db.add(b2)
    db.flush()
    f2 = Floor(building_id=b2.id, level=1)
    db.add(f2)
    db.flush()
    db.add(
        Unit(
            building_id=b2.id,
            floor_id=f2.id,
            code="A-1.01",
            net_area=Decimal(1),
            gross_area=Decimal(1),
        )
    )
    db.commit()
    amb = client.post(
        f"{API}/projects/{project.id}/assets/suggest",
        json={"filenames": ["A-1.01.svg"]},
        headers=_h(architect),
    ).json()[0]
    assert amb["status"] == "ambiguous" and len(amb["candidates"]) == 2

    manifest = b"filename,kind,building_code,entrance_code,floor_level,unit_code\nplan.svg,UNIT_PLAN,B2,,1,A-1.01\nx.svg,RENDER,NOPE,,,\n"
    rows = client.post(
        f"{API}/projects/{project.id}/assets/manifest",
        files={"file": ("manifest.csv", manifest, "text/csv")},
        headers=_h(architect),
    ).json()
    assert rows[0]["status"] == "matched" and rows[0]["building_code"] == "B2"
    assert rows[1]["status"] == "unmatched"
    viewer = world["users"][Role.VIEWER]  # type: ignore[index]
    assert (
        client.post(
            f"{API}/projects/{project.id}/assets/suggest",
            json={"filenames": names},
            headers=_h(viewer),
        ).status_code
        == 403
    )


def _asset(
    client: TestClient,
    user: object,
    building_id: object,
    kind: str,
    name: str,
    data: bytes,
    **extra: str,
) -> object:
    return client.post(
        f"{API}/architecture",
        data={"building_id": str(building_id), "kind": kind, **extra},
        files={"file": (name, data, "application/octet-stream")},
        headers=_h(user),  # type: ignore[arg-type]
    )


def test_cad_video_and_unsafe_uploads(client: TestClient, db: Session) -> None:
    world = make_world(db)
    users = world["users"]
    architect, manager, agent = (
        users[Role.ARCHITECT],
        users[Role.SALES_MANAGER],
        users[Role.SALES_AGENT],
    )  # type: ignore[index]
    unit: Unit = world["unit"]  # type: ignore[assignment]
    bid = unit.building_id
    cad = _asset(client, architect, bid, "CAD", "Building_B1.dwg", b"AC1032" + b"\x00" * 64)
    assert cad.status_code == 201, cad.text
    assert cad.json()["processing_status"] == "CONVERSION_UNAVAILABLE"  # never a fake conversion
    cad_id = cad.json()["id"]
    r = client.post(f"{API}/architecture/{cad_id}/submit", headers=_h(architect))
    assert r.status_code == 422  # CAD sources are never submitted for publication
    # Publication only through review; the manager cannot edit geometry either.
    r = client.put(
        f"{API}/architecture/{cad_id}",
        json={"revision": 1, "polygons": {}, "publish": True},
        headers=_h(manager),
    )
    assert r.status_code == 403
    assert client.get(f"{API}/public/architecture/{cad_id}/file").status_code == 404
    assert _asset(client, architect, bid, "CAD", "fake.dwg", b"MZ\x90\x00binary").status_code == 415
    assert (
        _asset(
            client, architect, bid, "VIDEO", "clip.mp4", b"\x00\x00\x00\x18ftypisom" + b"\x00" * 32
        ).status_code
        == 415
    )
    ok = _asset(
        client,
        architect,
        bid,
        "VIDEO",
        "clip.mp4",
        b"\x00\x00\x00\x18ftypisom" + b"avc1" + b"\x00" * 32,
    )
    assert ok.status_code == 201
    evil = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><script>alert(1)</script></svg>'
    assert (
        _asset(
            client, architect, bid, "FLOOR_PLAN_SVG", "f.svg", evil, floor_id=str(unit.floor_id)
        ).status_code
        == 415
    )
    good = art.facade([1], art.palette("OBR"))[0]
    assert _asset(client, agent, bid, "RENDER", "f.svg", good).status_code == 403
    facade = _asset(client, architect, bid, "RENDER", "f.svg", good).json()
    # Submitting a facade without polygons for review is refused.
    assert (
        client.post(f"{API}/architecture/{facade['id']}/submit", headers=_h(architect)).status_code
        == 422
    )


def test_floor_plan_pdf_explorer_and_draft_visibility(client: TestClient, db: Session) -> None:
    world = make_world(db)
    users = world["users"]
    architect, manager = users[Role.ARCHITECT], users[Role.SALES_MANAGER]  # type: ignore[index]
    agent, viewer = users[Role.SALES_AGENT], users[Role.VIEWER]  # type: ignore[index]
    unit: Unit = world["unit"]  # type: ignore[assignment]
    project: Project = world["project"]  # type: ignore[assignment]
    spec = art.UnitSpec(str(unit.id), unit.code, "2+1", "APARTMENT", None)
    svg, polys, _w, _h2 = art.floor_plan([spec], art.palette("OBR"), "Test floor 1")
    up = _asset(
        client,
        architect,
        unit.building_id,
        "FLOOR_PLAN_SVG",
        "Building_B1_Floor_01.svg",
        svg,
        floor_id=str(unit.floor_id),
    ).json()
    pid = up["id"]
    # Architect maps and submits; the publisher (manager) approves.
    r = client.put(
        f"{API}/architecture/{pid}", json={"revision": 1, "polygons": polys}, headers=_h(architect)
    )
    assert r.status_code == 200
    assert (
        client.post(f"{API}/architecture/{pid}/submit", headers=_h(architect)).json()[
            "review_status"
        ]
        == "PENDING_REVIEW"
    )
    assert (
        client.get(f"{API}/architecture/{pid}/file", headers=_h(viewer)).status_code == 404
    )  # draft hidden
    assert client.get(f"{API}/architecture/{pid}/file", headers=_h(architect)).status_code == 200
    rev = client.get(f"{API}/architecture/{project.id}", headers=_h(manager)).json()[0]["revision"]
    r = client.post(
        f"{API}/architecture/{pid}/approve", json={"revision": rev}, headers=_h(manager)
    )
    assert r.status_code == 200 and r.json()["review_status"] == "PUBLISHED"

    for who in (agent, viewer):
        pdf = client.get(f"{API}/architecture/{pid}/pdf", headers=_h(who))
        assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf"
        assert pdf.content.startswith(b"%PDF-") and b"/Title (MESSAJ CONSTRUCTION" in pdf.content
    public = client.get(f"{API}/public/architecture/{pid}/pdf")
    assert public.status_code == 200 and public.content.startswith(b"%PDF-")
    assert client.get(f"{API}/architecture/{pid}/pdf").status_code == 401

    # ERP explorer: same asset and polygons keyed by unit id; drafts only for editors.
    draft = _asset(
        client,
        architect,
        unit.building_id,
        "FLOOR_PLAN_SVG",
        "v2.svg",
        svg,
        floor_id=str(unit.floor_id),
    ).json()
    seen_agent = {
        a["id"]
        for a in client.get(
            f"{API}/architecture/{project.id}/explorer?drafts=true", headers=_h(agent)
        ).json()
    }
    seen_arch = {
        a["id"]
        for a in client.get(
            f"{API}/architecture/{project.id}/explorer?drafts=true", headers=_h(architect)
        ).json()
    }
    assert pid in seen_agent and draft["id"] not in seen_agent
    assert {pid, draft["id"]} <= seen_arch
    listed = next(
        a
        for a in client.get(f"{API}/architecture/{project.id}/explorer", headers=_h(agent)).json()
        if a["id"] == pid
    )
    assert set(listed["polygons"]) == {str(unit.id)}

    # An approved public original for this exact drawing is preferred over a derivative.
    original = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
    att = _asset(
        client,
        architect,
        unit.building_id,
        "ATTACHMENT",
        "Building_B1_Floor_01.pdf",
        original,
        floor_id=str(unit.floor_id),
        document_purpose="PUBLIC",
        document_for_id=pid,
    ).json()
    client.post(f"{API}/architecture/{att['id']}/submit", headers=_h(architect))
    client.post(f"{API}/architecture/{att['id']}/approve", headers=_h(manager))
    assert client.get(f"{API}/architecture/{pid}/pdf", headers=_h(agent)).content == original
    assert client.get(f"{API}/public/architecture/{pid}/pdf").content == original
    # ... but technical attachments are never public files.
    assert client.get(f"{API}/public/architecture/{att['id']}/file").status_code == 404


def test_plan_details_and_unit_detail_filter_sensitive_fields(
    client: TestClient, db: Session
) -> None:
    world = make_world(db)
    users = world["users"]
    unit: Unit = world["unit"]  # type: ignore[assignment]
    customer = world["customers"][0]  # type: ignore[index]
    plan = sales.PlanSpec(
        down_payment=Decimal("20000"),
        installments=1,
        first_due=date(2027, 1, 31),
        interval_months=1,
        method=PaymentMethod.BANK,
    )
    sales.create_sale(
        db,
        unit_id=unit.id,
        customer_id=customer.id,
        final_price=Decimal("100000"),
        plan=plan,
        agent_id=None,
    )
    url = f"{API}/floors/{unit.floor_id}/plan-details"
    mgr = client.get(url, headers=_h(users[Role.SALES_MANAGER])).json()[0]  # type: ignore[index]
    assert mgr["customer_name"] and mgr["agreement_total"] == "100000.00"
    arch = client.get(url, headers=_h(users[Role.ARCHITECT])).json()[0]  # type: ignore[index]
    assert (
        arch["customer_name"] is None
        and arch["agreement_total"] is None
        and arch["code"] == unit.code
    )
    detail = client.get(f"{API}/units/{unit.id}", headers=_h(users[Role.ARCHITECT])).json()  # type: ignore[index]
    assert detail["sale"] is None
    full = client.get(f"{API}/units/{unit.id}", headers=_h(users[Role.SALES_MANAGER])).json()  # type: ignore[index]
    assert full["sale"]["customer_name"] and full["sale"]["final_price"] == "100000.00"


def _docx(lines: list[str]) -> bytes:
    return templates.sample_docx("KONTRATË PREMTIMI (fiktive)", lines)


def test_contract_templates_validation_versions_and_rendering(
    client: TestClient, db: Session
) -> None:
    world = make_world(db)
    users = world["users"]
    admin, finance, manager = users[Role.ADMIN], users[Role.FINANCE], users[Role.SALES_MANAGER]  # type: ignore[index]

    def up(user: object, data: bytes, name: str = "promise.docx") -> object:
        return client.post(
            f"{API}/contract-templates",
            data={"contract_type": "PROMISE", "locale": "sq"},
            files={"file": (name, data, "application/octet-stream")},
            headers=_h(user),  # type: ignore[arg-type]
        )

    good = _docx(
        [
            "Blerësi: {{ customer.full_name }}",
            "Njësia {{ unit.code }}, sipërfaqja {{ unit.contract_area }} m²",
            "Totali {{ agreement.total }} {{ agreement.currency }}",
        ]
    )
    assert up(finance, good).status_code == 403
    assert up(admin, _docx(["{{ customer.nickname }}"])).status_code == 422  # unknown placeholder
    assert up(admin, b"%PDF-1.4 reference", "ref.pdf").status_code == 415  # PDF is not a template
    macro = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(good)) as src, zipfile.ZipFile(macro, "w") as dst:
        for i in src.infolist():
            dst.writestr(i, src.read(i.filename))
        dst.writestr("word/vbaProject.bin", b"x")
    assert up(admin, macro.getvalue()).status_code == 422
    v1 = up(admin, good).json()
    v2 = up(admin, good).json()
    assert (v1["version"], v2["version"], v2["status"]) == (1, 2, "DRAFT")
    assert set(v2["placeholders"]) == {
        "customer.full_name",
        "unit.code",
        "unit.contract_area",
        "agreement.total",
        "agreement.currency",
    }
    assert (
        client.post(f"{API}/contract-templates/{v2['id']}/activate", headers=_h(admin)).json()[
            "status"
        ]
        == "ACTIVE"
    )
    preview = client.get(f"{API}/contract-templates/{v2['id']}/preview", headers=_h(manager))
    assert "[unit.code]" in templates.text_of(preview.content)

    unit: Unit = world["unit"]  # type: ignore[assignment]
    customer = world["customers"][0]  # type: ignore[index]
    plan = sales.PlanSpec(
        down_payment=Decimal("20000"),
        installments=2,
        first_due=date(2027, 1, 31),
        interval_months=1,
        method=PaymentMethod.BANK,
    )
    sale = sales.create_sale(
        db,
        unit_id=unit.id,
        customer_id=customer.id,
        final_price=Decimal("100000"),
        plan=plan,
        agent_id=None,
    )
    contract = Contract(sale_id=sale.id, number="T-0099", template_code="promise_sq")
    db.add(contract)
    db.commit()
    r = client.post(f"{API}/contracts/{contract.id}/docx", headers=_h(manager))
    assert r.status_code == 200, r.text
    text = templates.text_of(r.content)
    assert unit.code in text and "100000.00" in text and "{{" not in text
    db.refresh(contract)
    assert contract.template_version == 2  # the version used is recorded on the draft


def test_project_readiness_reports_missing_material(client: TestClient, db: Session) -> None:
    world = make_world(db)
    project: Project = world["project"]  # type: ignore[assignment]
    viewer = world["users"][Role.VIEWER]  # type: ignore[index]
    r = client.get(f"{API}/projects/{project.id}/readiness", headers=_h(viewer)).json()
    assert r["ready"] is False
    assert {"facade", "floor_plans", "gallery", "contract_templates"} <= set(r["missing"])
    for fmt, magic in (("pdf", b"%PDF"), ("xlsx", b"PK"), ("csv", b"\xef\xbb\xbf")):
        exp = client.get(f"{API}/projects/{project.id}/readiness.{fmt}", headers=_h(viewer))
        assert exp.status_code == 200 and exp.content.startswith(magic)


def test_fictional_onboarding_package_imports_cleanly(
    client: TestClient, db: Session, tmp_path: object
) -> None:
    """The sample package onboards a brand-new project: workbook imports without errors,
    the manifest maps every architectural file and every DOCX template validates."""
    from pathlib import Path

    from app import onboarding_kit

    manager = make_world(db)["users"][Role.SALES_MANAGER]  # type: ignore[index]
    out = Path(str(tmp_path)) / "kit"
    files = onboarding_kit.build(out)
    assert len(files) >= 40
    batch = _upload(client, manager, (out / "inventory-lak.xlsx").read_bytes()).json()
    assert batch["summary"]["errors"] == 0 and batch["summary"]["units"]["create"] == 12
    assert client.post(f"{API}/imports/{batch['id']}/apply", headers=_h(manager)).status_code == 200
    project = db.scalar(select(Project).where(Project.code == "LAK"))
    assert project is not None
    rows = client.post(
        f"{API}/projects/{project.id}/assets/manifest",
        files={"file": ("asset-mapping.csv", (out / "asset-mapping.csv").read_bytes(), "text/csv")},
        headers=_h(manager),
    ).json()
    assert rows and all(r["status"] == "matched" for r in rows), [
        r for r in rows if r["status"] != "matched"
    ]
    suggested = client.post(
        f"{API}/projects/{project.id}/assets/suggest",
        json={"filenames": [p.name for p in (out / "architecture").iterdir()]},
        headers=_h(manager),
    ).json()
    assert all(r["status"] == "matched" for r in suggested), [
        r for r in suggested if r["status"] != "matched"
    ]
    for docx in (out / "templates").iterdir():
        used, unknown = templates.inspect(docx.read_bytes())
        assert used and not unknown
