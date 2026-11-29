# GTS TELECOM SRL — scraper peviitor.ro

Două surse publice: API-ul ANOFM filtrat după CIF și pagina „Roluri disponibile”
de pe site-ul firmei (`https://www.gts.ro/ro/roluri-disponibile`), cu data luată
din `JobPosting.datePosted` (JSON-LD).

## De ce există

- ANAF: `4419886` — GTS TELECOM SRL, J1993019010401, Str. Izvor 92-96, sector 5,
  București. Site-ul vechi din fișă (`gtstelecom.com`) e doar un lander; sitele
  real e `gts.ro` (pagina de contact confirmă nr. de înregistrare).
- La 29.11.2026: ofertă ANOFM live `3445669` (12.11.2026, expiră 18.12.2026),
  același anunț pe 9to5.ro (`status-publish`, 25.11.2026), plus două joburi
  proaspete pe site: „Senior Network & Security Delivery Engineer” (20.11.2026)
  și „Internship – Sisteme Integrate de Securitate” (28.10.2026).
- **Niciunul nu era în peviitor**: `/v1/scraper/jobs/?cif=4419886` -> 404 și
  `/v1/search/?company=GTS%20TELECOM%20SRL` -> 404.
- `anofm_runner.yml` nu asociază CIF-ul; code search în `peviitor-ro` /
  `peviitor-scrapers` după CIF / firmă / 9to5.ro -> 0 rezultate.

## Reguli

- numai GET public, fără autentificare;
- GDPR: nu copiem `contact_name` din ANOFM și nici date personale din formularele
  de aplicare de pe site;
- doar joburi cu `datePosted` / `created_at` în ultimele 180 de zile; joburile
  vechi de pe site (2021/2022, `validThrough` 2022-12-31) sunt ignorate;
- anti-dublare: URL-urile deja prezente pe CIF nu se reîncarcă;
- `python scraper.py` = dry run; `python scraper.py --upload` = upload;
- teste offline: `python -m unittest discover -s tests -v`.

## Workflow

`.github/workflows/scrape.yml` rulează zilnic la 06:55 UTC și la `workflow_dispatch`.
