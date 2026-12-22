import unittest
from app import body

class TestApp(unittest.TestCase):
    def test_health(self):
        self.assertEqual(body("/health"), (200, {"status": "ok"}))
    def test_missing(self):
        self.assertEqual(body("/missing")[0], 404)

if __name__ == "__main__":
    unittest.main()
