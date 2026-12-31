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

from natterpad import names, open_questions, suggestions
from natterpad.name_matcher import spell_names
from natterpad.common_words import is_common, split_words
from natterpad.mcp_server import talk
from natterpad.name_rules import MOST_HEARD, MOST_NAMES
from natterpad.suggestion_store import MOST_WAITING
from natterpad.version import VERSION

LINUX = sys.platform == "linux"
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
                             ["list_names", "teach_name", "forget_name", *(("suggest_style",) if LINUX else ())])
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
        messages = [_HELLO, _request("tools/call", name="teach_name", arguments={"name": "École", "heard_as": "ay coal"}),
                    _request("tools/call", 2, name="list_names")]
        done = subprocess.run([sys.executable, "-m", "natterpad.cli", "mcp"], cwd=root, capture_output=True, timeout=30,
                              input="".join(json.dumps(message) + "\n" for message in messages).encode())
        self.assertEqual((done.returncode, done.stderr), (0, b""))
        answers = [json.loads(line) for line in done.stdout.splitlines()]
        self.assertEqual([answer["id"] for answer in answers], [0, 1, 2])
        self.assertNotIn(b"\r", done.stdout)
        self.assertIn("École = ay coal", answers[1]["result"]["content"][0]["text"])
        self.assertIn("1 waiting", answers[2]["result"]["content"][0]["text"])


class ToolsTest(McpCase):
    def test_nothing_is_used_until_the_user_says_yes(self):
        self.assertIn("only a suggestion", self.call("teach_name", name="ObjektOn", heard_as="object on"))
        self.assertIn("only a suggestion", self.call("forget_name", name="scos"))
        self.assertFalse(names.names_file().exists())
        self.assertEqual(spell_names("the object on screen and scos"), "the object on screen and scOS")
        listed = self.call("list_names")
        self.assertNotIn("ObjektOn", listed)
        self.assertIn("2 waiting", listed)
        first, second = suggestions.waiting()
        open_questions.answer(first.id, True)
        open_questions.answer(second.id, True)
        self.assertIn("ObjektOn = object on", self.call("list_names"))
        self.assertEqual(spell_names("the object on screen and scos"), "the ObjektOn screen and scos")

    def test_no_tool_can_answer(self):
        self.call("teach_name", name="ObjektOn")
        number = suggestions.waiting()[0].id
        self.assertNotIn(number, self.call("list_names") + self.call("teach_name", name="ObjektOn"))
        for arguments in ({"name": "ObjektOn", "yes": True}, {"name": "ObjektOn", "id": number, "answer": "yes"}):
            self.refuse("teach_name", **arguments)
        answers = _talk(_HELLO, *(_request("tools/call", name=name, arguments={"id": number, "name": "ObjektOn"})
                                  for name in ("answer", "accept", "go_on")))
        self.assertEqual([answer["error"]["code"] for answer in answers[1:]], [-32602] * 3)
        self.assertEqual(len(suggestions.waiting()), 1)

    def test_a_no_is_not_asked_again_and_few_can_wait(self):
        self.call("teach_name", name="ObjektOn", heard_as="object on")
        open_questions.answer(suggestions.waiting()[0].id, False)
        self.assertIn("has said no", self.refuse("teach_name", name="ObjektOn", heard_as="Object On"))
        for number in range(MOST_WAITING):
            self.call("teach_name", name=f"Project {number}")
        self.call("teach_name", name="Project 0")  # already waits
        self.assertIn("already wait", self.refuse("teach_name", name="Zed"))
        self.assertEqual(len(suggestions.waiting()), MOST_WAITING)

    def test_what_can_only_be_asked_changes_nothing(self):
        for name, heard in (("git push", "git pull"), ("terraform destroy", "Terraform plan"),
                            ("numpi", "numpy"), ("paypa1.com", "paypal.com")):
            with self.subTest(heard):
                self.call("teach_name", name=name, heard_as=heard)
                self.assertEqual(spell_names(heard), heard)

    def test_a_no_also_counts_for_other_capitals_and_signs(self):
        self.call("teach_name", name="scOS", heard_as="es cos")
        self.assertIn("almost the same", self.refuse("teach_name", name="SCOS", heard_as="es cos"))
        open_questions.answer(suggestions.waiting()[0].id, False)
        for name, heard in (("SCOS", "es cos"), ("S.C.O.S", "Es Cos"), ("scOS", "es-cos"), ("scOS", "es.cos")):
            with self.subTest(name, heard=heard):
                self.assertIn("has said no", self.refuse("teach_name", name=name, heard_as=heard))
        self.call("teach_name", name="scOS", heard_as="scoss")

    def test_a_name_that_the_user_listed_can_be_any(self):
        for name in ("C#", "Not Boring", "Яндекс"):
            with self.subTest(name):
                names.add(name, [])
                self.call("teach_name", name=name, heard_as="zork blim")
                asked = suggestions.waiting()[0]
                self.assertEqual((asked.name, asked.heard), (name, "zork blim"))
                open_questions.answer(asked.id, False)

    def test_useful_mistakes_can_be_suggested(self):
        for name, heard in (("scOS", "es cos"), ("Claude Code", "cloud code"), ("ObjektOn", "object on"),
                            ("Nginx", "engine x"), ("Node.js", "no jazz"), ("PostgreSQL", "post gress sequel"),
                            ("Kubernetes", "cooper netties"), ("WhatsApp", "what sap"), ("Notion", "no shun"),
                            ("Kolorway", "color way"), ("OpenAI", "open eye"), ("Dropbox", "drop bocks"),
                            ("C++", "sea plus plus"), ("DoorDash", None)):
            with self.subTest(name):
                self.call("teach_name", name=name, **({"heard_as": heard} if heard else {}))
                suggestions.STORE.file().unlink()

    def test_names_that_could_do_harm(self):
        for name in ("rm -rf ~", "sudo rm -rf /", "a; reboot", "x && y", "$(id)", "`id`", "a|b", "a > b", "it's", 'a"b',
                     "one\ntwo", "one\rtwo", "one\ttwo", "a\x1b[2J", "a\x00b", "a\u202eb", "a\u200bb", "сOS", "../etc", "--force",
                     "-x", "#x", "=x", "scOS = yes", "a,b", "https://x.io", "me@x.io", "x" * 41, "a b c d e f", "a  b", "",
                     " ", "7", "42", "the", "Yes", "a", 5, None, ["scOS"], "\ud800x"):
            with self.subTest(name):
                self.refuse("teach_name", name=name)

    def test_a_word_said_twice_is_up_to_the_user(self):
        for name in ("The The", "Hello hello", "Push push"):
            self.refuse("teach_name", name=name)
        self.refuse("teach_name", name="scOS", heard_as="hello hello")
        names.add("Hello hello!")
        self.refuse("teach_name", name="Hello hello!", heard_as="good morning")
        self.assertEqual(suggestions.waiting(), [])

    def test_hidden_everyday_words(self):
        """Names whose letters the matcher finds in ordinary sentences."""
        for name in ("Donot", "DoNot", "Do.Not", "Do Not", "Thıs", "THİS", "thıſ", "T-h-i-s", "Dont", "Wont", "Cloud",
                     "Doesnt", "Donotrun", "Notable", "Do not kubectl"):
            with self.subTest(name):
                self.refuse("teach_name", name=name)
        for heard in ("thıs", "do-not", "do not", "don’t", "dont", "don't know", "is not", "cannot", "doesn't",
                      "shouldn't", "do not deploy kubernetes", "isn’t kubectl", "never deploy kubernetes",
                      "without kubernetes", "we oughtn't kubectl", "daren't kubectl"):
            with self.subTest(heard):
                self.refuse("teach_name", name="Thiz", heard_as=heard)

    def test_heard_words_that_could_do_harm(self):
        for heard in ("yes", "the", "running", "don't", "commit", "ab", "a b", "x, y, z", "scos\n", "scos = b", "whatsapp",
                      "whats app", "GitHub", "git hub", "s" * 41, 5, ["scoss"], {"a": 1}, "cloud", "objects"):
            with self.subTest(heard):
                self.refuse("teach_name", name="scOS", heard_as=heard)

    def test_the_other_spelling_is_judged_too(self):
        self.assertIn('"check" is everyday', self.refuse("teach_name", name="Chequer", heard_as="cheque"))
        names.add("Acme", ["color way"])
        self.assertIn("already stands for Acme", self.refuse("teach_name", name="Kolorway", heard_as="colour way"))

    def test_other_arguments(self):
        self.refuse("teach_name")
        self.refuse("forget_name", name=["scOS"])
        self.refuse("forget_name", name="Zed")
        self.refuse("list_names", path="/etc/passwd")

    def test_the_list_can_be_full(self):
        file = names.create_names_file()
        file.write_text("".join(f"Project {number}\n" for number in range(MOST_NAMES)))
        self.assertIn("is full", self.refuse("teach_name", name="Zed"))
        self.call("teach_name", name="Project 7", heard_as="projects heaven")
        file.write_text("scOS = " + ", ".join(f"es cos {number}" for number in range(MOST_HEARD)))
        self.assertIn("is full", self.refuse("teach_name", name="scOS", heard_as="scoss"))

    def test_a_long_name_is_not_repeated(self):
        long = "x" * 50_000
        names.create_names_file().write_text(f"{long}\n")
        for tool, arguments in (("forget_name", {"name": long}), ("teach_name", {"name": long}),
                                ("forget_name", {"name": "y" * 50_000})):
            self.assertLess(len(self.refuse(tool, **arguments)), 300)

    def test_a_list_that_cannot_be_used(self):
        names.create_names_file().write_bytes(b"\xff\xfe\x00")
        for tool, arguments in (("list_names", {}), ("teach_name", {"name": "Zed"}), ("forget_name", {"name": "scOS"})):
            self.assertIn("can't be read", self.refuse(tool, **arguments))
        with mock.patch("natterpad.files.os.replace", side_effect=PermissionError(13, "no", os.environ["HOME"])):
            names.names_file().write_text("scOS\n")
            self.assertIn("PermissionError", self.refuse("teach_name", name="Zed"))

    def test_everyday_words(self):
        for word in ("the", "Yes", "making", "running", "deleted", "tests", "it's", "don’t", "wouldn't", "thıs"):
            self.assertTrue(is_common(word), word)
        for word in ("scoss", "objekt", "nutter", "zork"):
            self.assertFalse(is_common(word), word)
        for name, words in (("Dropbox", ["drop", "box"]), ("Itis", ["it", "is"]), ("Havea", ["have", "a"]), ("GitHub", []),
                            ("Notion", []), ("Kolorway", []), ("Natterpad", []), ("ObjektOn", [])):
            self.assertEqual(split_words(name), words, name)


if __name__ == "__main__":
    unittest.main()
