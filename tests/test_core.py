import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from terminology_core import DictionaryError, Registry, TerminologyError, audit_record  # noqa: E402
from terminology_core import locale as loc  # noqa: E402
from terminology_core import render, text  # noqa: E402
from terminology_core.config import load_registry  # noqa: E402
from terminology_core.vectors import run_file  # noqa: E402

EXAMPLES = [ROOT / "examples" / "concepts", ROOT / "examples" / "dictionaries"]
DNA = "org.dna-sample"
KEY = "operation.assignment.commitment"


class VectorTests(unittest.TestCase):
    """Every language-neutral vector must pass on this implementation."""

    def test_vectors(self):
        files = sorted((ROOT / "test-vectors").glob("*.json"))
        self.assertGreaterEqual(len(files), 5)
        for f in files:
            for case_id, failures in run_file(f, ROOT):
                with self.subTest(vector=f"{f.name}::{case_id}"):
                    self.assertEqual(failures, [])


class LocaleTests(unittest.TestCase):
    def test_canonicalize(self):
        self.assertEqual(loc.canonicalize("zh-hant-tw"), "zh-Hant-TW")
        self.assertEqual(loc.canonicalize("EN-us"), "en-US")
        for bad in ("ja_JP", "", "x", "en-US-u-ca-gregory", None, "e" * 40):
            with self.subTest(bad=bad), self.assertRaises(TerminologyError):
                loc.canonicalize(bad)

    def test_chain(self):
        self.assertEqual(loc.chain("zh-Hant-TW"), ["zh-Hant-TW", "zh-Hant", "zh"])

    def test_direction(self):
        self.assertEqual(loc.direction("ar"), "rtl")
        self.assertEqual(loc.direction("he-IL"), "rtl")
        self.assertEqual(loc.direction("az-Arab"), "rtl")
        self.assertEqual(loc.direction("ku-Latn"), "ltr")
        self.assertEqual(loc.direction("ja"), "ltr")

    def test_plural(self):
        self.assertEqual([loc.plural_category("ar", n) for n in (0, 1, 2, 3, 11, 100)],
                         ["zero", "one", "two", "few", "many", "other"])
        self.assertEqual(loc.plural_category("fr", 0), "one")
        self.assertEqual(loc.plural_category("ja", 1), "other")


class TextTests(unittest.TestCase):
    def test_rules(self):
        self.assertEqual(text.check_text("講師", 64), [])
        self.assertEqual(text.check_text("می‌خواهم", 64), [], "ZWNJ is allowed")
        self.assertIn("forbidden_character", text.check_text("a⁦b", 64))
        self.assertIn("forbidden_character", text.check_text("a\nb", 64))
        self.assertIn("forbidden_character", text.check_text("a﻿b", 64))
        self.assertIn("not_nfc", text.check_text("é", 64))
        self.assertEqual(text.check_text(3, 64), ["not_string"])

    def test_template(self):
        self.assertEqual(text.template_placeholders("{a} and {b_2}"), ["a", "b_2"])
        self.assertIsNone(text.template_placeholders("{a"))
        self.assertIsNone(text.template_placeholders("{A}"))


class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.reg = Registry.load(EXAMPLES, default_locale="ja")

    def test_examples_clean(self):
        self.assertEqual([d.to_dict() for d in self.reg.errors()], [])

    def test_id_and_meaning_survive_dictionary_change(self):
        v1 = Registry.load(EXAMPLES, default_locale="ja", pins={"org.dna-sample.operation": "1.0.0"})
        a = v1.resolve(KEY, tenant=DNA, locale="ja")
        b = self.reg.resolve(KEY, tenant=DNA, locale="ja")
        self.assertNotEqual(a["text"], b["text"])
        self.assertEqual(a["concept"], b["concept"])
        self.assertEqual(v1.concepts[KEY], self.reg.concepts[KEY])
        self.assertNotEqual(v1.snapshot, self.reg.snapshot)

    def test_snapshot_deterministic(self):
        again = Registry.load(list(reversed(EXAMPLES)), default_locale="ja")
        self.assertEqual(again.snapshot, self.reg.snapshot)
        other_default = Registry.load(EXAMPLES, default_locale="en")
        self.assertNotEqual(other_default.snapshot, self.reg.snapshot)

    def test_audit_record_keeps_key_and_text_then(self):
        rec = audit_record(self.reg.resolve(KEY, tenant=DNA, locale="ja"))
        self.assertEqual(rec["concept_key"], KEY)
        self.assertEqual(rec["concept_id"], "opc-0007")
        self.assertEqual(rec["text"], "コミットメント")
        self.assertEqual(rec["source"]["version"], "1.1.0")
        with self.assertRaises(TerminologyError):
            audit_record(self.reg.resolve("operation.zzz", locale="ja"))

    def test_strict_load_raises(self):
        with self.assertRaises(DictionaryError) as cm:
            Registry.load(EXAMPLES + [ROOT / "test-vectors" / "fixtures" / "invalid"], strict=True)
        self.assertTrue(cm.exception.diagnostics)

    def test_duplicate_pack_version(self):
        src = ROOT / "examples" / "dictionaries" / "standard" / "operation.ja.json"
        same = Registry.load(EXAMPLES + [src], default_locale="ja")
        self.assertEqual(same.errors(), [])
        self.assertIn("same_pack_loaded_twice", {d.code for d in same.diagnostics})
        with tempfile.TemporaryDirectory() as tmp:
            data = json.loads(src.read_text(encoding="utf-8"))
            data["labels"][0]["value"] = "別内容"
            changed = Path(tmp) / "operation.ja.json"
            changed.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            reg = Registry.load(EXAMPLES + [changed], default_locale="ja")
        self.assertIn("duplicate_pack_version", {d.code for d in reg.errors()})
        self.assertEqual(reg.resolve(KEY, locale="ja")["status"], "missing",
                         "an ambiguous pack version is refused, not guessed")

    def test_tenant_cannot_see_other_tenant_anywhere(self):
        for key in self.reg.concepts:
            if self.reg.concepts[key].kind == "message":
                continue
            r = self.reg.resolve(key, tenant="org.harbor-sample", locale="ja", contexts=["type:chapter"])
            if r["status"] == "resolved":
                self.assertIn(r["source"]["tenant"], (None, "org.harbor-sample"), key)

    def test_ui_and_notification_share_resolver(self):
        role = self.reg.resolve("operation.training.role.trainer", tenant=DNA, locale="ja")
        msg = self.reg.format_message("operation.message.commitment_confirmed",
                                      {"actor": "A", "role": role["text"], "session": "S"},
                                      tenant=DNA, locale="ja")
        self.assertEqual(msg["snapshot"], role["snapshot"])
        self.assertEqual(msg["source"]["tenant"], DNA)
        self.assertIn("トレーナー", msg["text"])


class RevisionTests(unittest.TestCase):
    """B audit R1-R4 / N1 on PR #3 (ca1d36d)."""

    def test_lookup_path_order(self):
        reg = Registry.load(EXAMPLES, default_locale="ja")
        path = reg.lookup_path(DNA, "fr-CA", ("type:chapter",))
        self.assertEqual(path, [
            ("requested", DNA, "type:chapter", "fr-CA"), ("requested", DNA, "type:chapter", "fr"),
            ("requested", DNA, None, "fr-CA"), ("requested", DNA, None, "fr"),
            ("requested", None, "type:chapter", "fr-CA"), ("requested", None, "type:chapter", "fr"),
            ("requested", None, None, "fr-CA"), ("requested", None, None, "fr"),
            ("default_locale", None, "type:chapter", "ja"), ("default_locale", None, None, "ja"),
        ])
        # The default locale is never searched in a tenant scope.
        self.assertFalse([s for s in path if s[0] == "default_locale" and s[1] is not None])

    def test_default_locale_standard_only_even_without_standard_label(self):
        # Only the tenant has a ja label -> missing, not the tenant's word (standard display rule).
        with tempfile.TemporaryDirectory() as d:
            std = json.loads((ROOT / "examples/dictionaries/standard/operation.ja.json").read_text())
            std["labels"] = [lb for lb in std["labels"] if lb["concept"] != KEY]
            Path(d, "std.json").write_text(json.dumps(std, ensure_ascii=False))
            paths = [ROOT / "examples/concepts", ROOT / "examples/dictionaries/org-dna-sample", Path(d)]
            reg = Registry.load(paths, default_locale="ja")
            warned = {d.extra.get("concept") for d in reg.diagnostics if d.code == "no_standard_default_label"}
            self.assertIn(KEY, warned)
            self.assertEqual(reg.resolve(KEY, tenant=DNA, locale="ja")["text"], "コミットメント")
            r = reg.resolve(KEY, tenant=DNA, locale="fr")
            self.assertEqual(r["status"], "missing")
            self.assertEqual(r["display_fallback"], KEY)

    def test_strict_rejects_unknown_entry_field(self):
        with self.assertRaises(DictionaryError) as cm:
            Registry.load(EXAMPLES + [ROOT / "test-vectors/fixtures/typo"], default_locale="ja", strict=True)
        self.assertIn("unknown_entry_field", {d.code for d in cm.exception.diagnostics})

    def test_pin_on_identity_changed_pack_is_refused(self):
        with self.assertRaises(TerminologyError) as cm:
            Registry.load(EXAMPLES + [ROOT / "test-vectors/fixtures/identity"], default_locale="ja",
                          pins={"org.dna-sample.operation": "1.0.0"})
        self.assertEqual(cm.exception.code, "unknown_pin")

    def test_schema_never_more_lenient_than_loader(self):
        """N1: every dictionary the JSON Schema rejects must also be rejected (error) by the loader.

        Runs only when the optional `jsonschema` package is installed; the core stays stdlib-only."""
        try:
            import jsonschema
        except ImportError:
            self.skipTest("jsonschema not installed")
        from terminology_core.loader import load_file
        schema = json.loads((ROOT / "docs/contracts/dictionary.schema.json").read_text())
        validator = jsonschema.Draft202012Validator(schema)
        files = sorted((ROOT / "examples").rglob("*.json")) + sorted((ROOT / "test-vectors/fixtures").rglob("*.json"))
        checked = 0
        for f in files:
            data = json.loads(f.read_text(encoding="utf-8"))
            if data.get("format") != "terminology-core.dictionary/1" and f.parent.name != "structural":
                continue
            schema_ok = not list(validator.iter_errors(data))
            _, diags = load_file(f)
            loader_ok = not [d for d in diags if d.severity == "error"]
            with self.subTest(file=str(f.relative_to(ROOT))):
                if not schema_ok:
                    self.assertFalse(loader_ok, "schema rejects but loader accepts")
            checked += 1
        self.assertGreater(checked, 10)


class RenderTests(unittest.TestCase):
    def setUp(self):
        self.reg = load_registry(paths=EXAMPLES + [ROOT / "test-vectors" / "fixtures" / "unsafe"],
                                 default_locale="en")

    def test_html_escaped(self):
        r = self.reg.resolve("operation.training.role.trainer", tenant="org.unsafe-sample", locale="en")
        html = render.html_text(r)
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)

    def test_message_template_and_params_escaped(self):
        r = self.reg.format_message("operation.message.commitment_confirmed",
                                    {"actor": "<img src=x onerror=1>", "role": "R", "session": "S"},
                                    tenant="org.unsafe-sample", locale="en")
        html = render.html_message(r)
        self.assertNotIn("<img", html)
        self.assertNotIn("<b>", html)
        self.assertIn("&lt;b&gt;<bdi>&lt;img", html)

    def test_plain_params_all_isolated(self):
        r = self.reg.format_message("operation.message.commitment_confirmed",
                                    {"actor": "مدرب", "role": "Trainer", "session": "S"}, locale="en")
        plain = render.plain_message(r)
        self.assertTrue(plain.startswith(text.FSI + "مدرب" + text.PDI))
        self.assertIn(text.FSI + "Trainer" + text.PDI, plain)

    def test_plain_ltr_params_isolated_in_rtl_message(self):
        # B N2: LTR/neutral params (Latin, digits, punctuation) in an RTL sentence.
        r = self.reg.format_message("operation.message.commitment_confirmed",
                                    {"actor": "A-1 (Sample)", "role": "R2", "session": "S 3."},
                                    tenant="org.harbor-sample", locale="ar")
        self.assertEqual(r["direction"], "rtl")
        plain = render.plain_message(r)
        for value in ("A-1 (Sample)", "R2", "S 3."):
            self.assertIn(text.FSI + value + text.PDI, plain)
        self.assertEqual(plain.replace(text.FSI, "").replace(text.PDI, ""), r["text"])


class CliTests(unittest.TestCase):
    def run_cli(self, *args, cwd=None):
        return subprocess.run([sys.executable, str(ROOT / "bin" / "term"), *args],
                              capture_output=True, text=True, cwd=cwd or "/")

    def test_resolve_json_from_any_cwd(self):
        p = self.run_cli("resolve", KEY, "--tenant", DNA, "--locale", "ja", "--json")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout)["text"], "コミットメント")

    def test_invariance(self):
        p = self.run_cli("invariance", "--tenant", DNA, "--locale", "ja",
                         "--pin-before", "org.dna-sample.operation=1.0.0",
                         "--pin-after", "org.dna-sample.operation=1.1.0", "--json")
        self.assertEqual(p.returncode, 0, p.stderr)
        out = json.loads(p.stdout)
        self.assertTrue(out["ok"])
        self.assertEqual(out["label_changes"],
                         [{"concept": KEY, "id": "opc-0007", "before": "コミット", "after": "コミットメント"}])

    def test_demo_and_validate(self):
        self.assertEqual(self.run_cli("validate").returncode, 0)
        p = self.run_cli("demo", "--tenant", "org.harbor-sample", "--locale", "en", "--json")
        demo = json.loads(p.stdout)
        self.assertEqual(demo["rows"][0]["action"]["text"], "Withdraw")
        self.assertEqual(demo["rows"][1]["action"]["text"], "Pledge to lead")

    def test_error_exit_codes(self):
        p = self.run_cli("resolve", KEY, "--locale", "ja_JP")
        self.assertEqual(p.returncode, 2)
        self.assertEqual(json.loads(p.stderr)["error"], "invalid_request")
        self.assertEqual(self.run_cli("resolve", "operation.none", "--locale", "ja").returncode, 3)
        bad = str(ROOT / "test-vectors" / "fixtures" / "invalid")
        self.assertEqual(self.run_cli("validate", "--dict", str(ROOT / "examples" / "concepts"),
                                      "--dict", bad).returncode, 1)


if __name__ == "__main__":
    unittest.main()
