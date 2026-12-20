"""Connector protocol tests with no real network or credentials."""
from contextlib import redirect_stdout, redirect_stderr
from email.message import Message
from io import BytesIO, StringIO
import json
import os
import unittest
from unittest.mock import patch

if __package__:
    from . import connectors as c
else:
    import connectors as c


DEMO = {"steps": [{"op": "open", "app": "sheet"}, {"op": "sum"}, {"op": "plot"},
                  {"op": "note"}, {"op": "speak"}]}
GOAL = "Otwórz arkusz, policz sumę, narysuj wykres, zapisz notatkę i odczytaj wynik."
ENV = {"PAGEVM_OQLLM_MODEL": "lab/text", "PAGEVM_OQLLM_KEY": "fake-secret-for-unit-test"}


def response(data, url=c.CHAT, mime="application/json"):
    stream = BytesIO(data if isinstance(data, bytes) else json.dumps(data).encode())
    stream.headers = Message()
    stream.headers.add_header("Content-Type", mime)
    stream.status = 200
    stream.geturl = lambda: url
    return stream


def chat(data):
    return {"choices": [{"finish_reason": "stop", "message": {
        "role": "assistant", "content": json.dumps(data)}}]}


def invoke(*args):
    out, err = StringIO(), StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = c.main(list(args))
    return code, out.getvalue(), err.getvalue()


class OfflineConnectorTests(unittest.TestCase):
    def setUp(self):
        opener = patch.object(c.urllib.request, "build_opener")
        self.network = opener.start()
        self.addCleanup(opener.stop)
        self.send = self.network.return_value.open

    def test_listing_and_local_parser_need_no_network(self):
        self.assertIn("planning", json.loads(invoke()[1]))
        self.assertEqual(json.loads(invoke("plan", GOAL)[1]), DEMO)
        self.assertEqual(c.local_plan("Otwórz terminal potem otwórz notatnik"),
                         {"steps": [{"op": "open", "app": "terminal"}, {"op": "open", "app": "notes"}]})
        self.assertEqual(invoke("plan", "zainstaluj aplikację")[0], 2)
        self.network.assert_not_called()

    def test_get_metadata_no_key_no_extra_data(self):
        url = c.META["cotutorial"][0]
        self.send.return_value = response({"service": "api.cotutorial.com", "version": "0.9.0",
                                         "endpoints": ["GET /v1/templates", "POST /unrecognized"],
                                         "extra": ENV["PAGEVM_OQLLM_KEY"]}, url)
        with patch.dict(os.environ, ENV, clear=True):
            result = c.metadata("cotutorial")
        req = self.send.call_args.args[0]
        self.assertEqual(req.full_url, url)
        self.assertEqual(req.get_method(), "GET")
        self.assertIsNone(req.get_header("Authorization"))
        self.assertIsNone(req.data)
        self.assertEqual(result, {"version": "0.9.0", "declared": ["GET /v1/templates"]})

    def test_all_excludes_local_daemon_reports_failure_without_response_body(self):
        self.send.side_effect = OSError("private diagnostic")
        code, out, err = invoke("metadata", "all")
        self.assertEqual(code, 1)
        self.assertNotIn("private diagnostic", out + err)
        self.assertNotIn("tellmesh", json.loads(out))
        self.assertTrue(all(call.args[0].full_url.startswith("https://") for call in self.send.call_args_list))

    def test_endpoint_pin_redirect_size_domain_and_mime(self):
        with self.assertRaises(c.Rejected):
            c._request("https://example.org/")
        with self.assertRaises(c.Rejected):
            c._request(c.META["cotutorial"][0], b"x", "bad")
        with self.assertRaises(c.Rejected):
            c._NoRedirect().redirect_request()
        self.network.assert_not_called()
        for stream in (response(b" " * 32769), response({}, "https://example.org/"),
                       response({}, mime="text/plain"), response(b"\xff"), response([])):
            self.send.return_value = stream
            with self.assertRaises(c.Rejected):
                c._request(c.CHAT, b"{}", "fake")

    def test_remote_requires_explicit_model_and_filters_suspicious_prompts(self):
        for env in ({}, dict(ENV, PAGEVM_OQLLM_MODEL="poa/v1"),
                    dict(ENV, PAGEVM_OQLLM_MODEL="oqlos/system-one-router")):
            with patch.dict(os.environ, env, clear=True):
                self.assertEqual(invoke("plan", GOAL, "--send")[0], 2)
        with patch.dict(os.environ, ENV, clear=True):
            for bad in (ENV["PAGEVM_OQLLM_KEY"], "hasło 123", "test\nabc", "x" * 501, "https://example.org"):
                self.assertEqual(invoke("plan", bad, "--send")[0], 2)
        self.network.assert_not_called()

    @patch.dict(os.environ, ENV, clear=True)
    def test_remote_single_post_returns_only_inspectable_plan(self):
        self.send.return_value = response(chat(DEMO))
        code, out, err = invoke("plan", GOAL, "--send")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), DEMO)
        self.assertEqual(err, "")
        self.send.assert_called_once()
        req = self.send.call_args.args[0]
        self.assertEqual(req.get_method(), "POST")
        self.assertEqual(req.full_url, c.CHAT)
        self.assertEqual(req.get_header("Authorization"), "Bearer " + ENV["PAGEVM_OQLLM_KEY"])
        payload = json.loads(req.data)
        self.assertEqual(payload["messages"][-1], {"role": "user", "content": GOAL})
        self.assertNotIn("tools", payload)
        self.assertNotIn(ENV["PAGEVM_OQLLM_KEY"], req.data.decode() + out)
        self.assertEqual(self.network.call_args.args[0].proxies, {})

    @patch.dict(os.environ, ENV, clear=True)
    def test_rejects_malformed_and_tool_responses(self):
        for text, extra in [('{"steps":[{"op":"sum","op":"speak"}]}', {}),
                            (json.dumps(DEMO), {"tool_calls": [{}]}),
                            (json.dumps(DEMO), {"role": "user"}), ("not JSON", {})]:
            data = chat(DEMO)
            data["choices"][0]["message"].update({"content": text, **extra})
            self.send.return_value = response(data)
            code, out, err = invoke("plan", GOAL, "--send")
            self.assertEqual((code, out), (2, ""))
            self.assertNotIn(ENV["PAGEVM_OQLLM_KEY"], err)

    def test_strict_schema(self):
        steps = [{"op": "sum"}] * 12
        self.assertEqual(c.validate_plan({"steps": steps}), {"steps": steps})
        for bad in (None, {}, {"steps": []}, {"steps": steps + [{"op": "speak"}]},
                    {"steps": steps, "shell": "X"}, {"steps": [{"op": "sum", "file": "x"}]},
                    {"steps": [{"op": "open", "app": "remote"}]}, {"steps": [None]},
                    {"steps": [{"op": "install", "app": "sheet"}]},
                    {"steps": [{"op": "command", "text": "echo x"}]}):
            with self.assertRaises(c.Rejected):
                c.validate_plan(bad)

    def test_tellmesh_reports_only_known_side_effect_free_queries(self):
        rows = [{"id": name, "uri": uri, "type": "query", "side_effects": i == 0}
                for i, (name, uri) in enumerate(c.TELL_QUERIES.items())]
        self.send.side_effect = [
            response({"agent": "hypervisor-dashboard", "ok": True, "version": "0.1.0"}, c.META["tellmesh"][0]),
            response({"capabilities": rows}, c.META["tellmesh"][1])]
        result = c.metadata("tellmesh")
        self.assertNotIn(rows[0]["id"], result["queries"])
        self.assertEqual(len(result["queries"]), 2)
        self.assertTrue(all(call.args[0].proxies == {} for call in self.network.call_args_list))

    def test_mismatched_host_contract_versions(self):
        self.send.side_effect = [response({"service": "lockerless", "schema": "wellmanifest.nl-api-llm/api-manifest/v1",
                                           "version": version, "operations": []}, url)
                                 for version, url in zip(("0.17.0", "0.15.0"), c.META["lockerless"])]
        self.assertFalse(c.metadata("lockerless")["same_version"])

    def test_rejects_unexpected_issuer(self):
        self.send.return_value = response({"issuer": "https://unrelated.invalid"}, c.META["personauth"][0])
        with self.assertRaises(c.Rejected):
            c.metadata("personauth")


if __name__ == "__main__":
    unittest.main()
