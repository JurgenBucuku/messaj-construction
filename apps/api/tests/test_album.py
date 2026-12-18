"""Sales-album pages: PDF unit plans stored as images, and unit polygons from the key plan.

Fixtures are synthetic: a one-page "album" PDF with a key plan of three flats (AP_01..AP_03)
plus a big "AP_01" on the unit plan itself, and a floor-plan SVG with a title and three flats.
"""

import io
from typing import Any

import pypdfium2 as pdfium
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.rbac import Role
from app.modules.design import album, pdf, pdf_render

from .test_manual_authoring import _hierarchy, _unit, _users
from .test_onboarding import _asset
from .test_portal_requests import API, _h


def album_page(own: int | None = None, level: int = 1) -> bytes:
    """A4 page: photos area, a big unit label, and a key plan of 3 flats with small labels.

    With ``own`` it also carries the album's title for that apartment ("PLANIMETRIA E AP. 2").
    """
    ops = [
        "q 0.6 0.6 0.6 rg 20 500 250 300 re f Q",  # a "photo"
        "BT /F2 40 Tf 0 0 0 rg 60 420 Td (AP_01) Tj ET",  # the unit plan's own big label
        "q 0.39 0.39 0.4 RG 0.5 w",
    ]
    if own is not None:
        ops.insert(
            0, f"BT /F1 9 Tf 0 0 0 rg 40 820 Td (PLANIMETRIA E AP. {own}__1+1__KATI +{level}) Tj ET"
        )
    for i in range(3):
        x = 300 + i * 40
        ops.append(f"{x} 100 40 30 re S")
        ops.append(f"BT /F1 5 Tf 0 0 0 rg {x + 12} 113 Td (AP_0{i + 1}) Tj ET")
    ops.append("Q")
    meta = pdf.PdfMeta(title="album", lines=[], footer="")
    return pdf._document((595, 842), "\n".join(ops).encode("latin-1"), {}, meta)


FLOOR_SVG = (
    b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 120">'
    b'<rect x="5" y="2" width="70" height="4" fill="#000000"/>'  # the drawing title
    + b"".join(
        f'<rect x="{60 + i * 60}" y="60" width="60" height="45" fill="none" '
        f'stroke="#000000" stroke-width="2"/>'.encode()
        for i in range(3)
    )
    + b"</svg>"
)


def test_key_plan_labels_become_units_by_number() -> None:
    units = album.key_plan(album_page())
    assert sorted(u.label for u in units) == ["AP_01", "AP_02", "AP_03"]  # big label ignored
    expected = {"a": "T/K1A1", "b": "T/K1A2", "c": "T/K1A3", "h": "T/HK1A1"}
    result = album.proposals(album_page(), FLOOR_SVG, "image/svg+xml", expected)
    by_label = {p["label"]: p for p in result["proposals"]}
    # AP_01 is the floor's usual pattern (K1A1), not the hotel unit HK1A1 with the same number.
    assert {k: p["target_id"] for k, p in by_label.items()} == {
        "AP_01": "a",
        "AP_02": "b",
        "AP_03": "c",
    }
    xs = [x for x, _ in by_label["AP_01"]["points"]]
    ys = [y for _, y in by_label["AP_01"]["points"]]
    # Stretched over the drawing (x 0.2..0.8, y 0.5..0.875), the title band left out.
    assert 0.19 < min(xs) and max(xs) < 0.42 and 0.45 < min(ys) and max(ys) < 0.9
    assert result["unmatched"] == []


def _wide_page() -> bytes:
    """Key plan of two rows of 4 flats (AP_01..AP_08), drawn with dividing lines only."""
    ops = ["q 0.39 0.39 0.4 RG 0.5 w"]
    for row, y in enumerate((100, 60)):  # no closed outline per flat: lines only
        ops.append(f"300 {y} m 460 {y} l S 300 {y + 30} m 460 {y + 30} l S")
        for i in range(5):
            ops.append(f"{300 + i * 40} {y} m {300 + i * 40} {y + 30} l S")
        for i in range(4):
            n = row * 4 + i + 1
            ops.append(f"BT /F1 5 Tf 0 0 0 rg {315 + i * 40} {y + 13} Td (AP_0{n}) Tj ET")
    ops.append("Q")
    meta = pdf.PdfMeta(title="album", lines=[], footer="")
    return pdf._document((595, 842), "\n".join(ops).encode("latin-1"), {}, meta)


# Two rows of 4 flats between x 40..360 and y 40..110, with a ramp line and a stair outside.
WIDE_SVG = (
    b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 200">'
    + b'<rect x="10" y="150" width="380" height="3" fill="#000000"/>'  # a long outside line
    + b'<rect x="10" y="20" width="6" height="110" fill="#000000"/>'  # an outside stair
    + b"".join(
        f'<rect x="{40 + i * 80}" y="{y}" width="80" height="30" fill="none" '
        f'stroke="#000000" stroke-width="2"/>'.encode()
        for y in (40, 80)
        for i in range(4)
    )
    + b"</svg>"
)


def test_key_plan_is_fitted_on_the_walls_not_the_whole_drawing() -> None:
    units = album.key_plan(_wide_page())
    assert sorted(u.number for u in units) == [str(n) for n in range(1, 9)]  # lines only
    image = album._plan_image(WIDE_SVG, "image/svg+xml")
    x0, y0, x1, y1 = album.fit_box(image, units)
    # The apartments span x 40..360 of 400 (0.1..0.9); the outside stair would pull the plain box
    # out to 0.025.
    assert x0 == pytest.approx(0.1, abs=0.015) and x1 == pytest.approx(0.9, abs=0.015)
    assert y0 == pytest.approx(0.2, abs=0.03) and y1 == pytest.approx(0.55, abs=0.03)


def test_pdf_page_without_key_plan_is_refused() -> None:
    meta = pdf.PdfMeta(title="x", lines=[], footer="")
    blank = pdf._document((595, 842), b"q 0 0 0 rg 10 10 50 50 re f Q", {}, meta)
    with pytest.raises(album.AlbumError):
        album.key_plan(blank)


def test_content_box_skips_the_title() -> None:
    image = pdf_render.render(pdf.svg_drawing_pdf(FLOOR_SVG), 600)
    x0, y0, x1, y1 = pdf_render.content_box(image)
    w, h = image.size
    assert x0 / w == pytest.approx(0.2, abs=0.02) and y0 / h == pytest.approx(0.5, abs=0.03)
    assert x1 / w == pytest.approx(0.8, abs=0.02) and y1 / h == pytest.approx(0.875, abs=0.03)


@pytest.mark.db
def test_album_upload_proposals_auto_map_and_publish(client: TestClient, db: Session) -> None:
    users, _w = _users(db)
    mgr, arch, agent = users[Role.SALES_MANAGER], users[Role.ARCHITECT], users[Role.SALES_AGENT]
    h: dict[str, Any] = _hierarchy(client, mgr, "ALB1")
    bid, fid = h["building"]["id"], h["floor"]["id"]
    units = [_unit(client, mgr, fid, unit_code=f"T/K1A{n}").json() for n in (1, 2, 3)]
    page = album_page()

    floor = _asset(client, arch, bid, "FLOOR_PLAN_SVG", "Floor_1.svg", FLOOR_SVG, floor_id=fid)
    assert floor.status_code == 201, floor.text  # type: ignore[attr-defined]
    fpid = floor.json()["id"]  # type: ignore[attr-defined]
    # No album page on the floor yet: nothing to propose.
    r = client.get(f"{API}/architecture/{fpid}/album-proposals", headers=_h(arch))
    assert r.status_code == 422 and r.json()["code"] == "asset.album_source"

    # An album PDF as attachment stays a PDF.
    att = _asset(
        client, arch, bid, "ATTACHMENT", "K1A2.pdf", page, floor_id=fid, unit_id=units[1]["id"]
    )
    assert att.json()["content_type"] == "application/pdf"  # type: ignore[attr-defined]
    # As unit plan it is kept as the whole page, as an image (photos included); its PDF stays
    # behind it as the key-plan source, so one file in the manifest is enough.
    plan = _asset(
        client, arch, bid, "UNIT_PLAN", "K1A1.pdf", page, floor_id=fid, unit_id=units[0]["id"]
    )
    assert plan.status_code == 201, plan.text  # type: ignore[attr-defined]
    assert plan.json()["content_type"] == "image/webp"  # type: ignore[attr-defined]
    assert (
        client.get(f"{API}/architecture/{fpid}/album-proposals", headers=_h(agent)).status_code
        == 403
    )
    r = client.get(
        f"{API}/architecture/{fpid}/album-proposals?source={plan.json()['id']}",  # type: ignore[attr-defined]
        headers=_h(arch),
    )
    assert r.status_code == 200, r.text
    assert r.json()["source"]["filename"] == "K1A1.webp"
    proposed = {p["label"]: p.get("target_id") for p in r.json()["proposals"]}
    assert proposed == {f"AP_0{n}": units[n - 1]["id"] for n in (1, 2, 3)}

    # Whole project: polygons saved on the draft (never published by this step).
    r = client.post(f"{API}/projects/{h['project']['id']}/architecture/auto-map", headers=_h(arch))
    assert r.status_code == 200, r.text
    [row] = r.json()["plans"]
    assert row["status"] == "mapped" and row["ready"] is True and row["mapped"] == 3
    again = client.post(
        f"{API}/projects/{h['project']['id']}/architecture/auto-map", headers=_h(arch)
    )
    assert again.json()["plans"][0]["status"] == "has_regions"
    assert client.get(f"{API}/architecture/{fpid}/coverage", headers=_h(arch)).json()["ready"]

    r = client.post(
        f"{API}/projects/{h['project']['id']}/architecture/publish-ready", headers=_h(arch)
    )
    assert r.status_code == 200, r.text
    assert r.json()["plans"][0]["status"] == "published"


def _album(*pages: bytes) -> bytes:
    """Several one-page PDFs as one album PDF."""
    doc = pdfium.PdfDocument.new()
    for page in pages:
        src = pdfium.PdfDocument(page)
        doc.import_pages(src)
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def test_page_names_its_own_apartment_and_floor() -> None:
    own = album.page_unit(album_page(own=2, level=3))
    assert (own.number, own.level) == ("2", 3)
    # The key plan's labels (AP_01 … AP_03) name every flat: they are not the page's own.
    assert album.page_unit(album_page()).number is None
    pages = album.split_pages(_album(album_page(own=1), album_page(own=2)))
    assert [album.page_unit(p).number for p in pages] == ["1", "2"]


def _drop(client: TestClient, user: object, fid: str, name: str, data: bytes, **form: str) -> Any:
    return client.post(
        f"{API}/floors/{fid}/album/files",
        data=form,
        files={"file": (name, data, "application/octet-stream")},
        headers=_h(user),  # type: ignore[arg-type]
    )


@pytest.mark.db
def test_one_floor_from_its_album(client: TestClient, db: Session) -> None:
    users, _w = _users(db)
    mgr, arch, agent = users[Role.SALES_MANAGER], users[Role.ARCHITECT], users[Role.SALES_AGENT]
    h: dict[str, Any] = _hierarchy(client, mgr, "ALB2")
    fid = h["floor"]["id"]
    units = [_unit(client, mgr, fid, unit_code=f"T/K1A{n}").json() for n in (1, 2, 3)]
    ids = [u["id"] for u in units]

    assert _drop(client, agent, fid, "Floor.svg", FLOOR_SVG).status_code == 403
    # Nothing to draw on yet.
    r = client.post(f"{API}/floors/{fid}/album/map", headers=_h(arch))
    assert r.status_code == 422 and r.json()["code"] == "asset.album_floor_plan"

    r = _drop(client, arch, fid, "Floor.svg", FLOOR_SVG)
    assert r.status_code == 200, r.text
    assert [i["status"] for i in r.json()["items"]] == ["floor_plan"]
    # A whole album: one page per apartment, each linked by the number in its title.
    r = _drop(client, arch, fid, "album.pdf", _album(album_page(own=1), album_page(own=2)))
    assert r.status_code == 200, r.text
    assert [(i["status"], i["unit_id"]) for i in r.json()["items"]] == [
        ("unit_plan", ids[0]),
        ("unit_plan", ids[1]),
    ]
    # A page of another floor is never linked to the same number here, unless asked.
    other = album_page(own=3, level=5)
    assert _drop(client, arch, fid, "p.pdf", other).json()["items"][0]["status"] == "other_floor"
    r = _drop(client, arch, fid, "p.pdf", other, ignore_level="true")
    assert r.json()["items"][0]["unit_id"] == ids[2]
    # A number this floor does not have; and a file named after the unit code.
    assert _drop(client, arch, fid, "x.pdf", album_page(own=9)).json()["items"][0]["status"] == (
        "no_unit"
    )
    r = _drop(client, arch, fid, "T-K1A3.pdf", album_page())
    assert r.json()["items"][0]["unit_id"] == ids[2]

    r = client.post(f"{API}/floors/{fid}/album/map", headers=_h(arch))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "mapped" and body["ready"] is True
    assert all(u["polygon"] and u["unit_plan"] for u in body["units"])
    assert body["plan"]["published"] is False and len(body["plan"]["regions"]) == 3

    assert client.post(f"{API}/floors/{fid}/album/publish", headers=_h(agent)).status_code == 403
    r = client.post(f"{API}/floors/{fid}/album/publish", headers=_h(arch))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["failed"] == [] and body["plan"]["published"] is True and body["drafts"] == 0
    assert all(u["unit_plan"]["published"] for u in body["units"])
    assert client.get(f"{API}/floors/{fid}/album", headers=_h(arch)).json()["ready"] is True

    # A second plan of the same floor (the upper level of a duplex) is its own view.
    r = _drop(client, arch, fid, "Floor_upper.svg", FLOOR_SVG, view_key="upper")
    assert r.json()["items"][0]["status"] == "floor_plan"
    r = client.post(f"{API}/floors/{fid}/album/map?view=upper", headers=_h(arch))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["view"] == "upper" and body["views"] == ["default", "upper"] and body["ready"]
    r = client.post(f"{API}/floors/{fid}/album/publish", json={"view": "upper"}, headers=_h(arch))
    assert r.status_code == 200 and r.json()["plan"]["published"] is True
    # The main plan is untouched.
    main = client.get(f"{API}/floors/{fid}/album", headers=_h(arch)).json()
    assert main["plan"]["filename"] == "Floor.svg" and main["plan"]["published"] is True
