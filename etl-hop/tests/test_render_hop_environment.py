import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from render_hop_environment import REQUIRED, missing_variables, mongo_variables


class MongoUriTest(unittest.TestCase):
    def test_uri_decodes_credentials_and_auth_source(self):
        values = mongo_variables(
            "mongodb://etl:p%40ss@mongo.example/univ?authSource=admin&appName=hop",
            "",
        )
        self.assertEqual(values["HOP_MONGO_HOST"], "mongo.example")
        self.assertEqual(values["HOP_MONGO_PORT"], "27017")
        self.assertEqual(values["HOP_MONGO_PASSWORD"], "p@ss")
        self.assertEqual(values["HOP_MONGO_AUTH_SOURCE"], "admin")

    def test_database_override(self):
        values = mongo_variables("mongodb://localhost:27018/from-uri", "override")
        self.assertEqual(values["HOP_MONGO_DATABASE"], "override")
        self.assertEqual(values["HOP_MONGO_AUTH_SOURCE"], "override")
        self.assertEqual(values["HOP_MONGO_PORT"], "27018")

    def test_rejects_srv_and_other_mechanisms(self):
        with self.assertRaises(ValueError):
            mongo_variables("mongodb+srv://cluster.example/univ", "")
        with self.assertRaises(ValueError):
            mongo_variables("mongodb://h/univ?authMechanism=SCRAM-SHA-1", "")

    def test_rejects_multi_host_uri(self):
        with self.assertRaises(ValueError):
            mongo_variables("mongodb://mongo1,mongo2/univ", "")

    def test_requires_database(self):
        with self.assertRaises(ValueError):
            mongo_variables("mongodb://localhost", "")


class RequiredVariablesTest(unittest.TestCase):
    def test_reports_missing_and_blank(self):
        env = {key: "x" for key in REQUIRED}
        del env["DB_PORT"]
        env["ETL_DB_PASSWORD"] = "  "
        self.assertEqual(missing_variables(env), ["DB_PORT", "ETL_DB_PASSWORD"])

    def test_complete_environment(self):
        self.assertEqual(missing_variables({key: "x" for key in REQUIRED}), [])


if __name__ == "__main__":
    unittest.main()
