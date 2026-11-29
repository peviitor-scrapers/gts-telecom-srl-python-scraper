"""Offline tests for the GTS TELECOM scraper (no network access)."""

import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import scraper  # noqa: E402

ANOFM_ROW = {
    "id": 3445669,
    "created_at": "2026-11-12 13:59:38",
    "job_expiry_date": "2026-12-18",
    "employer_tax_code": "4419886",
    "occupation": "OPERATOR SUPORT TEHNIC PENTRU SERVICII DE COMUNICATII ELECTRONICE",
    "address_locality_name": "Municipiul București > MUNICIPIUL BUCURESTI > BUCURESTI SECTORUL 5",
    "work_regime_id": 4,
    "contact_name": None,
    "contact_email": "office@gts.ro",
    "contact_phone": "0312200200",
}

SITE_PAGE = """<html><head>
<script type="application/ld+json">{"@context":"https://schema.org","@graph":[
{"@type":"JobPosting","title":"Senior Network & Security Delivery Engineer",
"datePosted":"2026-11-20T10:06:58+0200","validThrough":"2022-12-31",
"jobLocation":{"@type":"Place","address":{"@type":"PostalAddress","addressLocality":"Bucuresti"}}}
]}</script></head><body>...</body></html>"""

OLD_SITE_PAGE = SITE_PAGE.replace("2026-11-20", "2021-01-20")


class TestHelpers(unittest.TestCase):
    def test_clean_location_bucharest(self):
        self.assertEqual(scraper.clean_location(
            "Municipiul București > MUNICIPIUL BUCURESTI > BUCURESTI SECTORUL 5"),
            "București")

    def test_clean_location_site(self):
        self.assertEqual(scraper.clean_location("Bucuresti"), "București")

    def test_parse_day(self):
        self.assertEqual(scraper.parse_day("2026-11-20T10:06:58+0200"),
                         date(2026, 11, 20))

    def test_freshness_window(self):
        today = date(2026, 11, 29)
        self.assertTrue(scraper.is_fresh(date(2026, 10, 28), today))
        self.assertFalse(scraper.is_fresh(date(2022, 7, 27), today))
        self.assertFalse(scraper.is_fresh(date(2026, 12, 1), today))

    def test_workmode_hybrid(self):
        self.assertEqual(scraper.WORKMODE_BY_REGIME.get(4), "hybrid")


class TestAnofm(unittest.TestCase):
    def test_build_job_without_personal_data(self):
        row = dict(ANOFM_ROW)
        job = {
            "url": scraper.JOB_URL + str(row["id"]),
            "title": row["occupation"],
            "company": scraper.COMPANY,
            "cif": scraper.CIF,
            "location": [scraper.clean_location(row["address_locality_name"])],
            "date": scraper.parse_day(row["created_at"]).isoformat(),
            "status": "scraped",
            "workmode": scraper.WORKMODE_BY_REGIME[row["work_regime_id"]],
        }
        self.assertEqual(job["url"],
                         "https://mediere.anofm.ro/app/module/mediere/job/3445669")
        self.assertEqual(job["location"], ["București"])
        self.assertEqual(job["date"], "2026-11-12")
        self.assertEqual(job["workmode"], "hybrid")
        for secret in ("office@gts.ro", "0312200200"):
            self.assertNotIn(secret, repr(job))


class TestSite(unittest.TestCase):
    def test_extracts_json_ld_job(self):
        posting = scraper.json.loads(scraper.re.search(
            r'<script[^>]*type="application/ld\+json"[^>]*>([\s\S]*?)</script>',
            SITE_PAGE, scraper.re.I).group(1))["@graph"][0]
        day = scraper.parse_day(posting["datePosted"])
        self.assertTrue(scraper.is_fresh(day, date(2026, 11, 29)))
        self.assertEqual(posting["title"], "Senior Network & Security Delivery Engineer")
        # validThrough din 2022 e o eroare de date pe site; nu o folosim.
        self.assertLess(scraper.parse_day(posting["validThrough"]), day)

    def test_old_site_job_is_skipped(self):
        posting = scraper.json.loads(scraper.re.search(
            r'<script[^>]*type="application/ld\+json"[^>]*>([\s\S]*?)</script>',
            OLD_SITE_PAGE, scraper.re.I).group(1))["@graph"][0]
        self.assertFalse(scraper.is_fresh(scraper.parse_day(posting["datePosted"]),
                                          date(2026, 11, 29)))


if __name__ == "__main__":
    unittest.main()
