import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import session_cost  # noqa: E402


def line(req_id, inp, create, read, out=10):
    return json.dumps({
        "requestId": req_id,
        "message": {"role": "assistant", "usage": {
            "input_tokens": inp,
            "cache_creation_input_tokens": create,
            "cache_read_input_tokens": read,
            "output_tokens": out,
        }},
    })


class ScanTest(unittest.TestCase):
    def write(self, lines):
        fd, path = tempfile.mkstemp(suffix=".jsonl")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        self.addCleanup(os.remove, path)
        return path

    def test_totals(self):
        path = self.write([
            line("a", 5, 1000, 0),
            line("b", 5, 200, 1000),
            line("c", 5, 300, 1200),
        ])
        r = session_cost.scan(path)
        self.assertEqual(r["requests"], 3)
        self.assertEqual(r["input_billed"], 1005 + 1205 + 1505)
        self.assertEqual(r["cache_read"], 2200)
        self.assertEqual(r["context_now"], 1505)
        self.assertEqual(r["context_peak"], 1505)
        self.assertEqual(r["output"], 30)

    def test_same_request_counted_once(self):
        path = self.write([line("a", 5, 1000, 0), line("a", 5, 1000, 0)])
        self.assertEqual(session_cost.scan(path)["requests"], 1)

    def test_ignores_noise(self):
        path = self.write([
            "not json with \"usage\"",
            json.dumps({"message": {"role": "user", "usage": {"input_tokens": 9}}}),
            line("a", 1, 0, 0),
        ])
        self.assertEqual(session_cost.scan(path)["requests"], 1)

    def test_verdict_levels(self):
        base = {"requests": 10, "context_now": 50_000}
        self.assertIn("healthy", session_cost.verdict(base)[-1])
        self.assertIn("getting expensive", session_cost.verdict({**base, "context_now": 250_000})[-1])
        self.assertIn("expensive session", session_cost.verdict({**base, "requests": 400})[-1])


if __name__ == "__main__":
    unittest.main()
