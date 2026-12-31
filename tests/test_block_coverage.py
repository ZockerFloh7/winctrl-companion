"""Every Blockly block in the editor has an automated test and is implemented."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EDITOR_JS = ROOT / "static" / "editor.js"
TESTS = ROOT / "tests"

# Built-in Blockly blocks from the variable category; editor.js does not name them.
VARIABLE_BLOCKS = {"variables_set", "variables_get", "math_change"}
# Start marker only; it has no action in the executor.
START_BLOCKS = {"winctrl_when"}


def editor_block_types():
    source = EDITOR_JS.read_text(encoding="utf-8")
    types = set(re.findall(r'type:\s*"(winctrl_[a-z_]+)"', source))
    types |= {"winctrl_" + name for name in re.findall(r'^action\("([a-z_]+)"', source, re.M)}
    types |= {"winctrl_" + name + "_value" for name in re.findall(r'^valueAction\("([a-z_]+)"', source, re.M)}
    types.discard("winctrl_")
    types |= set(re.findall(r'"((?:controls|logic|math|variables)_[a-z_]+|text)"', source))
    return types | VARIABLE_BLOCKS


def quoted_in(block_type, source):
    return f'"{block_type}"' in source or f"'{block_type}'" in source


class BlockCoverageTests(unittest.TestCase):
    def test_every_editor_block_appears_in_tests(self):
        own = Path(__file__).name
        test_source = "\n".join(
            p.read_text(encoding="utf-8") for p in sorted(TESTS.glob("test_*.py")) if p.name != own
        )
        untested = sorted(t for t in editor_block_types() if not quoted_in(t, test_source))
        self.assertEqual(untested, [], "Blockly blocks without a test: " + ", ".join(untested))

    def test_every_block_is_implemented_in_executor(self):
        source = (ROOT / "executor.py").read_text(encoding="utf-8") + (ROOT / "winctrl_extensions.py").read_text(encoding="utf-8")
        unimplemented = sorted(t for t in editor_block_types() - START_BLOCKS if not quoted_in(t, source))
        self.assertEqual(unimplemented, [], "Blockly blocks not handled in executor: " + ", ".join(unimplemented))


if __name__ == "__main__":
    unittest.main(verbosity=2)
