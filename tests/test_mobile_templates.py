import unittest
from pathlib import Path


TEMPLATES_DIR = Path(__file__).resolve().parents[1] / "templates"
TABLE_WRAPPER = (
    'class="table-scroll" role="region" '
    'aria-label="Tabel horizontaal schuiven" tabindex="0"'
)


class MobileTemplateTests(unittest.TestCase):
    def test_every_table_has_an_accessible_scroll_container(self):
        for path in TEMPLATES_DIR.glob("*.html"):
            with self.subTest(template=path.name):
                source = path.read_text()
                table_count = source.count("<table")
                if not table_count:
                    continue
                self.assertEqual(source.count(TABLE_WRAPPER), table_count)
                self.assertEqual(source.count("</table></div>"), table_count)


if __name__ == "__main__":
    unittest.main()
