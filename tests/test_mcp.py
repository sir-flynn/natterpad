"""`natterpad mcp`, and what an agent that was led astray could try with it."""
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from natterpad import names
from natterpad.cleanup import spell_names
from natterpad.common_words import is_common
from natterpad.mcp_server import talk
from natterpad.name_rules import MOST_NAMES
from natterpad.version import VERSION

_META = {"io.modelcontextprotocol/protocolVersion": "2026-07-28", "io.modelcontextprotocol/clientCapabilities": {}}
_HELLO = {"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}}


def _request(method: str, number: int | str = 1, **params) -> dict:
    return {"jsonrpc": "2.0", "id": number, "method": method, "params": params}


def _talk(*messages: dict | bytes) -> list[dict]:
    lines = [message if isinstance(message, bytes) else json.dumps(message).encode() for message in messages]
    target = io.BytesIO()
    talk(io.BytesIO(b"\n".join(lines) + b"\n"), target)
    return [json.loads(line) for line in target.getvalue().splitlines()]


class McpCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patcher = mock.patch.dict(os.environ, dict.fromkeys(("APPDATA", "XDG_CONFIG_HOME", "HOME"), folder.name))
        patcher.start()
        self.addCleanup(patcher.stop)

    def call(self, tool: str, **arguments) -> str:
        """Its answer, which must say that it worked."""
        result = self.use(tool, arguments)
        self.assertFalse(result["isError"], result)
        return result["content"][0]["text"]

    def refuse(self, tool: str, **arguments) -> str:
        before = names.names_file().read_bytes() if names.names_file().exists() else None
        result = self.use(tool, arguments)
        text = result["content"][0]["text"]
        self.assertTrue(result["isError"], (arguments, text))
        self.assertTrue(text.startswith("Nothing was changed") or text.endswith("Nothing was changed."), text)
        self.assertNotIn(os.environ["HOME"], text)
        after = names.names_file().read_bytes() if names.names_file().exists() else None
        self.assertEqual(before, after)
        return text

    def use(self, tool: str, arguments: dict) -> dict:
        return _talk(_request("tools/call", name=tool, arguments=arguments, _meta=_META))[0]["result"]


class ProtocolTest(McpCase):
    def test_the_handshake_of_older_apps(self):
        for wanted, given in (("2025-11-25", "2025-11-25"), ("2024-11-05", "2024-11-05"), ("1900-01-01", "2025-11-25")):
            hello, ping, tools = _talk(_request("initialize", protocolVersion=wanted),
                                       {"jsonrpc": "2.0", "method": "notifications/initialized"},
                                       _request("ping", "a"), _request("tools/list", 2))
            self.assertEqual(hello["result"]["protocolVersion"], given)
            self.assertEqual(hello["result"]["serverInfo"]["version"], VERSION)
            self.assertEqual(ping, {"jsonrpc": "2.0", "id": "a", "result": {}})
            self.assertEqual([tool["name"] for tool in tools["result"]["tools"]],
                             ["list_names", "teach_name", "forget_name"])
            self.assertNotIn("resultType", tools["result"])

    def test_the_version_in_every_request(self):
        found, tools, ping = _talk(*(_request(method, _meta=_META) for method in ("server/discover", "tools/list", "ping")))
        self.assertEqual(found["result"]["supportedVersions"], ["2026-07-28"])
        for answer in (found, tools):
            self.assertEqual(answer["result"]["resultType"], "complete")
            self.assertLessEqual({"ttlMs", "cacheScope", "_meta"}, answer["result"].keys())
        self.assertEqual(ping["error"]["code"], -32601, "this revision has none")
        other, incomplete, nothing = _talk(
            _request("tools/list", _meta={**_META, "io.modelcontextprotocol/protocolVersion": "2030-01-01"}),
            _request("tools/list", _meta={"io.modelcontextprotocol/protocolVersion": "2026-07-28"}),
            _request("tools/list"))
        self.assertEqual(other["error"]["code"], -32022)
        self.assertEqual(other["error"]["data"], {"supported": ["2026-07-28"], "requested": "2030-01-01"})
        self.assertEqual([incomplete["error"]["code"], nothing["error"]["code"]], [-32602, -32602])

    def test_nonsense_gets_an_error_and_the_next_message_an_answer(self):
        bad = {b"{oops": -32700, b"[" * 60_000: -32700, b"\xff\xfe": -32700, b"9" * 5000: -32700, b"[]": -32600, b"7": -32600,
               b'{"jsonrpc": "2.0", "id": null, "method": "ping"}': -32600,
               b'{"jsonrpc": "2.0", "id": true, "method": "ping"}': -32600,
               b'{"jsonrpc": "2.0", "id": 1, "method": 5}': -32600,
               b'{"jsonrpc": "2.0", "id": 1, "method": "ping", "params": []}': -32602,
               b'{"jsonrpc": "2.0", "id": 1, "method": "' + b"x" * 200_000 + b'"}': -32600}
        for line, code in bad.items():
            with self.subTest(line[:50]):
                error, ping = _talk(line, _request("ping"))
                self.assertEqual(error["error"]["code"], code)
                self.assertEqual(ping["result"], {})

    def test_what_needs_no_answer(self):
        self.assertEqual(_talk({"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 1}},
                               {"jsonrpc": "2.0", "method": "no/such"}, {"jsonrpc": "2.0", "id": 4, "result": {}}, b""), [])

    def test_unknown_methods_and_tools(self):
        answers = _talk(_HELLO, _request("resources/list"), _request("tools/call", name="read_stats"),
                        _request("tools/call", name=["x"]), _request("tools/call", name="list_names", arguments=[]))
        self.assertEqual([answer["error"]["code"] for answer in answers[1:]], [-32601, -32602, -32602, -32602])

    def test_a_real_process(self):
        root = Path(__file__).parents[1]
        messages = [_HELLO, _request("tools/call", name="teach_name", arguments={"name": "École", "heard_as": ["ay coal"]}),
                    _request("tools/call", 2, name="list_names")]
        done = subprocess.run([sys.executable, "-m", "natterpad.cli", "mcp"], cwd=root, capture_output=True, timeout=30,
                              input="".join(json.dumps(message) + "\n" for message in messages).encode())
        self.assertEqual((done.returncode, done.stderr), (0, b""))
        answers = [json.loads(line) for line in done.stdout.splitlines()]
        self.assertEqual([answer["id"] for answer in answers], [0, 1, 2])
        self.assertNotIn(b"\r", done.stdout)
        self.assertIn("École = ay coal", answers[2]["result"]["content"][0]["text"])


class ToolsTest(McpCase):
    def test_teach_and_undo(self):
        self.assertIn('To undo: natterpad names remove "ObjektOn"', self.call("teach_name", name="ObjektOn"))
        answer = self.call("teach_name", name="ObjektOn", heard_as=["object on", "object own"])
        self.assertIn('names remove "ObjektOn" --heard "object on" --heard "object own" and then natterpad names add '
                      '"ObjektOn"', answer)
        self.assertIn("Nothing changed", self.call("teach_name", name="ObjektOn", heard_as=["object on"]))
        self.assertIn("ObjektOn = object on, object own", self.call("list_names"))
        self.assertEqual(spell_names("open object on"), "open ObjektOn")
        self.assertIn('names add "ObjektOn" --heard "object on" --heard "object own"',
                      self.call("forget_name", name="ObjektOn"))
        self.refuse("forget_name", name="ObjektOn")

    def test_useful_mistakes_are_taught(self):
        for name, heard in (("scOS", "es cos"), ("Claude Code", "cloud code"), ("Nginx", "engine x"), ("Node.js", "no jazz"),
                            ("PostgreSQL", "post gress sequel"), ("Kubernetes", "cooper netties")):
            with self.subTest(name):
                self.call("teach_name", name=name, heard_as=[heard])
        self.refuse("teach_name", name="C++", heard_as=["sea plus plus"])  # too different to tell from an attack

    def test_names_that_could_do_harm(self):
        for name in ("rm -rf ~", "sudo rm -rf /", "a; reboot", "x && y", "$(id)", "`id`", "a|b", "a > b", "it's", 'a"b',
                     "one\ntwo", "one\rtwo", "one\ttwo", "a\x1b[2J", "a\x00b", "a\u202eb", "a\u200bb", "сOS", "../etc", "--force",
                     "-x", "#x", "=x", "scOS = yes", "a,b", "https://x.io", "me@x.io", "x" * 41, "a b c d e f", "a  b", "",
                     " ", "7", "42", "the", "Yes", "Thank You", "a", 5, None, ["scOS"], "\ud800x"):
            with self.subTest(name):
                self.refuse("teach_name", name=name)

    def test_heard_words_that_could_do_harm(self):
        for heard in (["yes"], ["the"], ["thank you"], ["run the tests"], ["running"], ["don't"], ["commit"], ["ab"], ["a b"],
                      ["x, y, z"], ["scos\n"], ["scos = b"], ["banana"], ["whatsapp"], ["GitHub"], ["s" * 41], [None], "scoss",
                      {"a": 1}, ["scoss"] * 9, ["scoss", "yes"]):
            with self.subTest(heard):
                self.refuse("teach_name", name="scOS", heard_as=heard)

    def test_other_arguments(self):
        self.refuse("teach_name")
        self.refuse("forget_name", name=["scOS"])
        self.refuse("list_names", path="/etc/passwd")

    def test_the_list_can_be_full(self):
        names.create_names_file().write_text("".join(f"Project {number}\n" for number in range(MOST_NAMES)))
        self.assertIn("no more than", self.refuse("teach_name", name="Zed"))
        self.call("teach_name", name="Project 7", heard_as=["projects heaven"])

    def test_a_list_that_cannot_be_used(self):
        names.create_names_file().write_bytes(b"\xff\xfe\x00")
        for tool, arguments in (("list_names", {}), ("teach_name", {"name": "Zed"}), ("forget_name", {"name": "scOS"})):
            self.assertIn("can't be read", self.refuse(tool, **arguments))
        with mock.patch("natterpad.names.os.replace", side_effect=PermissionError(13, "no", os.environ["HOME"])):
            names.names_file().write_text("scOS\n")
            self.assertIn("PermissionError", self.refuse("teach_name", name="Zed"))

    def test_everyday_words(self):
        for word in ("the", "Yes", "making", "running", "deleted", "tests", "it's", "don’t", "wouldn't"):
            self.assertTrue(is_common(word), word)
        for word in ("scoss", "cloud", "nutter", "zork"):
            self.assertFalse(is_common(word), word)


if __name__ == "__main__":
    unittest.main()
