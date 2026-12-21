import os
import unittest
from unittest.mock import patch

from backend.main import get_allowed_frontend_origins, is_allowed_frontend_origin


class FrontendOriginConfigTests(unittest.TestCase):
    def test_comma_separated_origins_are_normalized_and_deduplicated(self):
        with patch.dict(os.environ, {
            "RG_FRONTEND_ORIGIN": " https://rg-assistant-web-staging.onrender.com/ , https://rg-assistant-web.onrender.com,https://rg-assistant-web.onrender.com "
        }):
            self.assertEqual(
                get_allowed_frontend_origins(),
                (
                    "https://rg-assistant-web-staging.onrender.com",
                    "https://rg-assistant-web.onrender.com",
                ),
            )

    def test_only_explicitly_configured_origins_are_allowed(self):
        with patch.dict(os.environ, {
            "RG_FRONTEND_ORIGIN": "https://rg-assistant-web-staging.onrender.com,https://rg-assistant-web.onrender.com"
        }):
            self.assertTrue(is_allowed_frontend_origin("https://rg-assistant-web-staging.onrender.com"))
            self.assertTrue(is_allowed_frontend_origin("https://rg-assistant-web.onrender.com/"))
            self.assertFalse(is_allowed_frontend_origin("https://attacker.example"))

    def test_empty_configuration_falls_back_to_staging_default(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(
                get_allowed_frontend_origins(),
                ("https://rg-assistant-web-staging.onrender.com",),
            )


if __name__ == "__main__":
    unittest.main()
