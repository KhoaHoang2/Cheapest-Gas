"""Unit tests for gas_finder.py using mocked Scrappa API responses."""

import os
import smtplib
import unittest
from unittest.mock import MagicMock, patch

import gas_finder


class TestHaversineMiles(unittest.TestCase):
    def test_same_coordinates_returns_zero(self) -> None:
        self.assertAlmostEqual(
            gas_finder.haversine_miles(42.0451, -88.0834, 42.0451, -88.0834),
            0.0,
            places=6,
        )

    def test_known_distance_between_cities(self) -> None:
        # Chicago (41.8781, -87.6298) to Milwaukee (43.0389, -87.9065) is ~81-83 miles great-circle
        dist = gas_finder.haversine_miles(41.8781, -87.6298, 43.0389, -87.9065)
        self.assertGreater(dist, 80.0)
        self.assertLess(dist, 84.0)


class TestParseLatLon(unittest.TestCase):
    def test_valid_lat_lon_string(self) -> None:
        coords = gas_finder.parse_lat_lon("42.0451, -88.0834")
        self.assertEqual(coords, (42.0451, -88.0834))

    def test_valid_lat_lon_without_spaces(self) -> None:
        coords = gas_finder.parse_lat_lon("37.7749,-122.4194")
        self.assertEqual(coords, (37.7749, -122.4194))

    def test_zip_code_returns_none(self) -> None:
        self.assertIsNone(gas_finder.parse_lat_lon("60173"))

    def test_city_state_returns_none(self) -> None:
        self.assertIsNone(gas_finder.parse_lat_lon("Schaumburg, IL"))

    def test_single_number_or_three_parts_returns_none(self) -> None:
        self.assertIsNone(gas_finder.parse_lat_lon("42.0"))
        self.assertIsNone(gas_finder.parse_lat_lon("42.0, -88.0, 10.0"))


class TestCalculateRewards(unittest.TestCase):
    def test_percentage_cashback_costco(self) -> None:
        # Costco: 4% cashback -> 0.04 * ($3.50 * 10 gal) = $1.40
        rewards = gas_finder.calculate_rewards("Costco Gasoline", 3.50, 10.0)
        self.assertAlmostEqual(rewards, 1.40, places=4)

    def test_cents_per_gallon_shell(self) -> None:
        # Shell: $0.05/gal -> 0.05 * 12 gal = $0.60
        rewards = gas_finder.calculate_rewards("Shell #1234", 3.80, 12.0)
        self.assertAlmostEqual(rewards, 0.60, places=4)

    def test_fallback_default_card_cashback(self) -> None:
        # Unknown station: 2% fallback -> 0.02 * ($3.00 * 12 gal) = $0.72
        rewards = gas_finder.calculate_rewards("Independent Gas", 3.00, 12.0)
        self.assertAlmostEqual(rewards, 0.72, places=4)


class TestFetchAndExtractHelpers(unittest.TestCase):
    @patch("gas_finder.requests.get")
    def test_fetch_stations_mocked_success(self, mock_get: MagicMock) -> None:
        mock_response = MagicMock()
        mock_response.json.return_value = {
            "success": True,
            "data": {
                "stations": {
                    "results": [
                        {
                            "name": "Costco",
                            "address": {"line1": "1375 N Meacham Rd", "locality": "Schaumburg", "region": "IL"},
                            "prices": [{"fuelProduct": "regular_gas", "credit": {"price": 3.19}}],
                        }
                    ]
                }
            },
        }
        mock_response.raise_for_status.return_value = None
        mock_get.return_value = mock_response

        results = gas_finder.fetch_stations("test-api-key", "60173", "regular")
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["name"], "Costco")
        mock_get.assert_called_once_with(
            "https://scrappa.co/api/gasbuddy/stations",
            headers={"Accept": "application/json", "X-API-KEY": "test-api-key"},
            params={"search": "60173", "fuel": 1},
            timeout=20,
        )

    @patch("gas_finder.requests.get")
    def test_fetch_stations_raises_on_api_failure(self, mock_get: MagicMock) -> None:
        mock_response = MagicMock()
        mock_response.json.return_value = {"success": False, "error": "Invalid key"}
        mock_response.raise_for_status.return_value = None
        mock_get.return_value = mock_response

        with self.assertRaises(RuntimeError):
            gas_finder.fetch_stations("bad-key", "60173", "regular")


class TestRankStations(unittest.TestCase):
    def setUp(self) -> None:
        self.sample_stations = [
            {
                "name": "Shell",
                "address": {"line1": "100 Main St", "locality": "Schaumburg", "region": "IL"},
                "distance": 0.5,
                "prices": [
                    {
                        "fuelProduct": "regular_gas",
                        "credit": {"price": 3.40},
                        "postedTime": "2026-12-10T14:30:00Z",
                    }
                ],
            },
            {
                "name": "Costco",
                "address": {"line1": "1375 N Meacham Rd", "locality": "Schaumburg", "region": "IL"},
                "latitude": 42.0551,
                "longitude": -88.0434,
                "prices": [
                    {
                        "fuelProduct": "regular_gas",
                        "price": 3.15,
                        "postedTime": "2026-12-10T15:00:00Z",
                    }
                ],
            },
            {
                "name": "BP",
                "address": "200 Golf Rd, Schaumburg, IL",
                "distance": 20.0,
                "prices": [
                    {
                        "fuelProduct": "regular_gas",
                        "cash": 3.10,
                        "postedTime": "2026-12-10T12:00:00Z",
                    }
                ],
            },
            {
                "name": "Mobil No Regular",
                "address": "300 Higgins Rd, Schaumburg, IL",
                "distance": 1.0,
                "prices": [
                    {"fuelProduct": "diesel", "price": 3.99},
                ],
            },
        ]

    def test_ranks_by_true_net_cost(self) -> None:
        # User coords close to Costco (~2.1 miles away)
        user_coords = (42.0451, -88.0834)
        ranked = gas_finder.rank_stations(
            self.sample_stations,
            user_coords=user_coords,
            fuel_type="regular",
            preferred_brand="any",
            gallons=12.0,
            mpg=28.0,
        )

        # Mobil has no regular price, so only 3 stations remain
        self.assertEqual(len(ranked), 3)

        # Costco ($3.15, ~2.16 mi, 4% off) should beat Shell ($3.40, 0.5 mi) and far BP (15 mi detour)
        self.assertEqual(ranked[0]["name"], "Costco")
        self.assertEqual(ranked[1]["name"], "Shell")
        self.assertEqual(ranked[2]["name"], "BP")

        # Verify monotonic ascending sort on net_cost
        net_costs = [s["net_cost"] for s in ranked]
        self.assertEqual(net_costs, sorted(net_costs))

        # Verify Google Maps URL is properly formatted
        self.assertTrue(
            ranked[0]["maps_url"].startswith("https://www.google.com/maps/search/?api=1&query=")
        )

    def test_brand_filtering_single_and_multiple(self) -> None:
        ranked_shell = gas_finder.rank_stations(
            self.sample_stations,
            user_coords=None,
            fuel_type="regular",
            preferred_brand="shell",
            gallons=12.0,
            mpg=28.0,
        )
        self.assertEqual([s["name"] for s in ranked_shell], ["Shell"])

        ranked_multi = gas_finder.rank_stations(
            self.sample_stations,
            user_coords=None,
            fuel_type="regular",
            preferred_brand="bp, costco",
            gallons=12.0,
            mpg=28.0,
        )
        self.assertEqual({s["name"] for s in ranked_multi}, {"BP", "Costco"})


class TestBuildEmailHtml(unittest.TestCase):
    def test_normal_results_html(self) -> None:
        stations = [
            {
                "name": "Costco",
                "address": "1375 N Meacham Rd, Schaumburg, IL",
                "price": 3.15,
                "distance": 2.1,
                "detour_cost": 0.47,
                "rewards": 1.51,
                "net_cost": 36.76,
                "posted_time": "2026-12-10 15:00",
                "maps_url": "https://www.google.com/maps/search/?api=1&query=Costco",
            },
            {
                "name": "Shell",
                "address": "100 Main St, Schaumburg, IL",
                "price": 3.40,
                "distance": 0.5,
                "detour_cost": 0.12,
                "rewards": 0.60,
                "net_cost": 40.32,
                "posted_time": "2026-12-10 14:30",
                "maps_url": "https://www.google.com/maps/search/?api=1&query=Shell",
            },
        ]
        html = gas_finder.build_email_html(stations, "60173", "regular", 12.0, 28.0)
        self.assertIn("Best Gas Near You (Regular)", html)
        self.assertIn("#1 Recommended Stop", html)
        self.assertIn("Costco", html)
        self.assertIn("$36.76", html)
        self.assertIn("https://www.google.com/maps/search/?api=1&query=Costco", html)
        self.assertIn("Navigate Now", html)

    def test_empty_results_html(self) -> None:
        html = gas_finder.build_email_html([], "99999", "diesel", 12.0, 28.0)
        self.assertIn("No matching gas stations found for '99999' (diesel).", html)
        self.assertIn("Try broadening your brand filter", html)


class TestSendEmail(unittest.TestCase):
    def test_missing_or_empty_credentials_raises(self) -> None:
        with patch.dict(os.environ, {"GMAIL_ADDRESS": "", "GMAIL_APP_PASSWORD": ""}, clear=False):
            with self.assertRaises(ValueError):
                gas_finder.send_email("Test", "<p>Body</p>")

    @patch("gas_finder.smtplib.SMTP_SSL")
    def test_strips_spaces_from_app_password(self, mock_ssl: MagicMock) -> None:
        mock_server = mock_ssl.return_value.__enter__.return_value
        with patch.dict(
            os.environ,
            {
                "GMAIL_ADDRESS": " user@gmail.com \n",
                "GMAIL_APP_PASSWORD": "abcd efgh ijkl mnop\n",
            },
            clear=False,
        ):
            gas_finder.send_email("Subject", "<p>Hi</p>")

        mock_ssl.assert_called_once_with("smtp.gmail.com", 465, timeout=20)
        mock_server.login.assert_called_once_with("user@gmail.com", "abcdefghijklmnop")
        mock_server.sendmail.assert_called_once()

    @patch("gas_finder.smtplib.SMTP")
    @patch("gas_finder.smtplib.SMTP_SSL")
    def test_falls_back_to_starttls_on_disconnect(
        self, mock_ssl: MagicMock, mock_smtp: MagicMock
    ) -> None:
        ssl_server = mock_ssl.return_value.__enter__.return_value
        ssl_server.login.side_effect = smtplib.SMTPServerDisconnected(
            "Connection unexpectedly closed"
        )
        tls_server = mock_smtp.return_value.__enter__.return_value

        with patch.dict(
            os.environ,
            {"GMAIL_ADDRESS": "user@gmail.com", "GMAIL_APP_PASSWORD": "abcdefghijklmnop"},
            clear=False,
        ):
            gas_finder.send_email("Subject", "<p>Hi</p>")

        mock_smtp.assert_called_once_with("smtp.gmail.com", 587, timeout=20)
        tls_server.starttls.assert_called_once()
        tls_server.login.assert_called_once_with("user@gmail.com", "abcdefghijklmnop")
        tls_server.sendmail.assert_called_once()


if __name__ == "__main__":
    unittest.main()
