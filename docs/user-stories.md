# User stories (onboarding release)

The acceptance criteria are in `acceptance-criteria.md` and are referenced as AC-n.

1. **As a Sales Manager** I download the inventory template, fill it in and upload it, so that a new project's buildings, floors and units exist in the ERP without a developer. *(AC-1…AC-6)*
2. **As a Sales Manager** I see every validation error per row before anything is written, so that I can correct the workbook safely. *(AC-2, AC-3)*
3. **As a Sales Manager** I can re-import a corrected workbook, so that fixes are applied without duplicates and without touching sold or reserved units. *(AC-4, AC-5)*
4. **As an Architect** I upload many drawings at once and get mapping suggestions from the file names, so that I do not map every file by hand — while ambiguous files must be reviewed. *(AC-7, AC-8)*
5. **As an Architect** I keep the original DWG/DXF files in the system unchanged, so that the source is preserved even though it is not rendered. *(AC-9)*
6. **As an Architect** I draw floor and apartment polygons and submit them for review; **as a Sales Manager** I approve and publish them, so that only checked geometry goes public. *(AC-10, AC-11)*
7. **As a Sales Agent** I explore the same facade and floor plans in the ERP as customers see on the website, with internal details I am allowed to see, so that I can advise customers accurately. *(AC-12, AC-13)*
8. **As a Sales Agent or a visitor** I download a floor or apartment plan as a PDF, so that it can be printed and shared. *(AC-14, AC-15)*
9. **As an Administrator** I upload versioned DOCX contract templates with validated placeholders, so that contracts are generated from approved texts and signed contracts are never altered. *(AC-16…AC-18)*
10. **As a Sales Manager** I see a readiness checklist per project and export it, so that I know exactly which materials are missing before publication. *(AC-19)*
11. **As the client** I receive a materials checklist and a complete sample package, so that I know what to prepare and in which format. *(AC-20)*
12. **As the product owner** I see the complete V8 commercial and financial workflow and the clearing workflow verified in a browser, so that regressions are caught before Sprint Reviews. *(AC-21, AC-22)*

## Architectural Studio

13. **As an Architect**, I land in an Architectural Studio. There I upload facades, floor plans, apartment plans and DWG/DXF sources, draw polygons linked to floors and units, and submit them for approval. This way the architectural assets are under my control, without developers. *(AC-24, AC-25)*
14. **As a Sales Manager**, I review publication requests in a visitor-experience preview and approve or reject them, without editing geometry. This way only checked drawings go live, and the current version stays live until then. *(AC-26, AC-27)*
15. **As an Architect**, I replace a published drawing and must re-check the polygon alignment before it can be approved. This way geometry never silently drifts. *(AC-28)*
16. **As a visitor or Sales Agent**, I see the same approved geometry on the website and in the ERP, coloured by live inventory availability. *(AC-29, AC-30)*


## December 7 scope audit

As a restricted agent I see only assigned units. As an engineer I sign off a reviewed revision before it reaches site. As Finance I separate beneficiary money from our receivable and reconcile both. As an owner I can access only my verified fiscal PDF.


## P01.2

As an authorized staff member I switch project context without carrying the previous project's filters into the new workspace. As a customer on the official site I can retry an authenticated reservation request without duplicating it.


## P01.3 additions

- As an administrator I grant a project, a specific unit or both, then revoke them without changing another user's identity.
- As a property collaborator I work with allowed records from a single card, including documents and history when my role permits.
- As an engineer I review assigned technical documents. As a site architect I work from approved plans and construction changes.
- As a Finance user I can review a customer's consolidated or project-specific position and trust the selected scope of report exports.
