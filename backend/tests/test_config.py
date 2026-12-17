import os
import unittest
from unittest.mock import patch

from fogwatch.config import SUPPORTED_AIRPORTS, load_config


class TestConfig(unittest.TestCase):
    def test_supported_airports(self) -> None:
        self.assertEqual(
            SUPPORTED_AIRPORTS,
            ("VIDP", "VAAH", "VABB", "VOBL", "VOMM", "VOHS", "VECC"),
        )

    def test_defaults_and_env_override(self) -> None:
        with patch.dict(
            os.environ,
            {
                "AWS_REGION": "ap-south-1",
                "TRIPS_TABLE_NAME": "CustomTrips",
                "ALLOWED_ORIGINS": "https://app.example.com, https://alt.example.com",
            },
            clear=True,
        ):
            cfg = load_config()
            self.assertEqual(cfg.aws_region, "ap-south-1")
            self.assertEqual(cfg.trips_table_name, "CustomTrips")
            self.assertEqual(cfg.observations_table_name, "FogWatchObservations")
            self.assertEqual(
                cfg.allowed_origins,
                ("https://app.example.com", "https://alt.example.com"),
            )
            self.assertFalse(cfg.test_mode_enabled)


if __name__ == "__main__":
    unittest.main()
