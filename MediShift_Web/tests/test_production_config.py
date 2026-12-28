import unittest
from app.config import validate_settings

class ProductionSettingsTests(unittest.TestCase):
    def test_secure_production_settings(self):
        good={"MEDISHIFT_ENV":"production","MEDISHIFT_DEMO":"0","COOKIE_SECURE":"1","PUBLIC_ORIGIN":"https://medishift.example"}
        validate_settings("postgresql://db/test",False,good)
        for overrides in ({"COOKIE_SECURE":"0"},{"PUBLIC_ORIGIN":"http://medishift.example"},
                          {"PUBLIC_ORIGIN":"https://medishift.example/path"},
                          {"PUBLIC_ORIGIN":"https://user:pass@medishift.example"},
                          {"PUBLIC_ORIGIN":"https://medishift.example:invalid"},
                          {"MEDISHIFT_DEMO":"true"},{"MEDISHIFT_ENV":"prod"}):
            with self.subTest(overrides=overrides), self.assertRaises(RuntimeError):
                validate_settings("postgresql://db/test",False,{**good,**overrides})
        with self.assertRaises(RuntimeError):
            validate_settings("sqlite:///tmp/test",False,good)
        with self.assertRaises(RuntimeError):
            validate_settings("postgresql://db/test",True,good)

    def test_local_config(self):
        validate_settings("sqlite:///tmp/test",True,{"MEDISHIFT_ENV":"local"})
        with self.assertRaises(RuntimeError):
            validate_settings("mysql://db/test",False,{})
