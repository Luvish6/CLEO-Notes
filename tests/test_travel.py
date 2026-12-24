import unittest
from unittest.mock import patch

from travel import mentions, resolve_reference


class TravelTests(unittest.TestCase):
    def test_only_literal_location_candidates(self):
        found = mentions("Visit Fushimi Inari Shrine. Try Nishiki Market. A lovely place to eat.")
        self.assertEqual(found,[
            ("Fushimi Inari Shrine","attractions","Visit Fushimi Inari Shrine."),
            ("Nishiki Market","activities","Try Nishiki Market."),
        ])

    def test_invalid_references_do_not_request_provider(self):
        with patch("travel.fetch_node") as fetch:
            for url in (
                "https://example.test/node/123", "https://www.openstreetmap.org:444/node/15",
                "https://www.openstreetmap.org/#map=10/10/10",
                "https://www.openstreetmap.org/?mlat=NaN&mlon=10",
                "https://www.openstreetmap.org/?mlat=10&mlat=20&mlon=10",
            ):
                with self.subTest(url=url), self.assertRaises(ValueError):
                    resolve_reference(url,True)
            fetch.assert_not_called()

    def test_node_uses_provider_coordinates_instead_of_supplied_viewport(self):
        with patch("travel.fetch_node",return_value=(31.9,-81.6)) as fetch:
            result = resolve_reference("https://www.openstreetmap.org/node/4326396331?mlat=5&mlon=9",False)
        fetch.assert_called_once_with(4326396331)
        self.assertEqual(result,(31.9,-81.6,"https://www.openstreetmap.org/node/4326396331","osm_node"))
