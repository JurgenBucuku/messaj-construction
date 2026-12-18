# Fictional onboarding package — "Liqeni Apartments" (code LAK)

FICTIONAL demo data for development and staging only. Never import it into Production. The drawings are staging illustrations without dimensions.

| File | Use |
|---|---|
| `inventory-template.xlsx` | Empty inventory template |
| `inventory-sample-template.xlsx` | Template with fictional example rows |
| `inventory-lak.xlsx` | Complete workbook for the new project LAK (1 building, 1 entrance, 3 floors, 12 apartments) |
| `architecture/Building_A_Facade_South.svg` | Facade render |
| `architecture/Building_A_Entrance_01_Floor_0N.svg/.pdf` | Floor plans (SVG for the explorer, PDF as approved original) |
| `architecture/A-N0M.svg/.pdf` | Apartment plans |
| `asset-mapping.csv` | Mapping manifest for all architectural files |
| `templates/*.docx` | Six fictional contract templates using every supported placeholder |
| `technical-specification-demo.pdf` | Sample technical document (kept private) |

Steps:
1. **Import Center → Inventory import:** upload `inventory-lak.xlsx`, check the preview, confirm.
2. **Architectural assets:** drop the files from `architecture/` (or apply `asset-mapping.csv`), review, and upload as drafts.
3. **Editor:** draw the floor polygons on the facade and the apartment polygons on each plan; submit; publish.
4. **Project → Public website:** publish the project. Check the public page, ERP inventory and the PDF downloads.

Regenerate the package with `cd apps/api && python -m app.onboarding_kit ../../docs/onboarding-sample`.
