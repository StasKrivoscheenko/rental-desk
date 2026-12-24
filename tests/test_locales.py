"""Кожен рядок інтерфейсу має переклад усіма мовами, з тими самими підстановками."""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from rentaldesk.i18n import DEFAULT, JS_MESSAGES, LANGUAGES, catalogue

SOURCES = [*ROOT.glob("rentaldesk/*.py"), *ROOT.glob("templates/*.html"), ROOT / "server_manager.py", ROOT / "server_admin.py"]
CALL = re.compile(r"""\b(?:_|N_|T|ngettext|self\.t)\(\s*(?:"((?:[^"\\]|\\.)*)"|'((?:[^'\\]|\\.)*)')(?: if [^,]+? else "((?:[^"\\]|\\.)*)")?""")


def messages():
    found = set(JS_MESSAGES)
    for path in SOURCES:
        if path.is_file():
            for match in CALL.finditer(path.read_text(encoding="utf-8")):
                found.update(text.replace("\\n", "\n").replace("\\'", "'") for text in match.groups() if text)
    return {text for text in found if re.search("[А-Яа-яІіЇїЄєҐґ]", text)}


class LocaleTest(unittest.TestCase):
    def test_translations_are_complete(self):
        expected = messages()
        for language in LANGUAGES:
            if language == DEFAULT:
                continue
            known = catalogue(language)
            self.assertEqual(sorted(expected - set(known)), [], f"{language}: немає перекладу")
            self.assertEqual(sorted(set(known) - expected), [], f"{language}: зайві рядки")
            for source, translated in known.items():
                self.assertEqual(sorted(re.findall(r"{\w+}", source)), sorted(re.findall(r"{\w+}", translated)), f"{language}: {source}")
                self.assertTrue(translated.strip(), source)


if __name__ == "__main__":
    unittest.main()
