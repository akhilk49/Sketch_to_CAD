"""SolidWorks rebuild: consent, cost limit, tool limits, measuring and acceptance. Fake Claude and fake SolidWorks."""
import json
from types import SimpleNamespace as NS
import time

import anthropic
import cadquery as cq
from fastapi.testclient import TestClient
import pytest

from sketch_to_cad import solidworks_build as sb
from sketch_to_cad.interpretation import MockProvider
from sketch_to_cad.showcase import create_app
from test_showcase import saved_session

TOOLS = [{"name": n, "description": n, "inputSchema": {"type": "object", "properties": {"name": {}, "size": {}}}}
         for n in ("add_extruded_profile", "add_hole", "add_fillet", "open_part", "save_part", "export", "close_part", "slice_mesh")]


class FakeSolidWorks:
    def __init__(self, solid, running=True):
        self.solid, self.running, self.calls = solid, running, []

    async def call(self, name, arguments=None):
        self.calls.append((name, arguments))
        if name == "get_status":
            return json.dumps({"ok": True, "connected": self.running}), False
        if name == "export":
            cq.exporters.export(self.solid, arguments["path"], exportType="STEP")
        if name in {"save_part", "screenshot"}:
            open(arguments["path"], "wb").write(b"saved")
        return '{"ok": true}', False

    must = sb.SolidWorks.must

    def __call__(self):
        return self

    async def __aenter__(self):
        return self, "server notes", TOOLS

    async def __aexit__(self, *error):
        return False


def tool(called, /, **arguments):
    return NS(type="tool_use", id="t1", name=called, input=arguments)


def reply(*content, stop="tool_use", tokens=1000):
    return NS(content=list(content), stop_reason=stop,
              usage=NS(input_tokens=tokens, output_tokens=100, cache_read_input_tokens=0, cache_creation_input_tokens=0))


DONE = reply(NS(type="text", text="Built the block."), stop="end_turn")


class FakeClient:
    def __init__(self, replies, count_error=None):
        self.replies, self.sent, self.count_error, self.messages = list(replies), [], count_error, self

    def __call__(self, **options):
        assert options["max_retries"] == 0
        return self

    def count_tokens(self, **body):
        if self.count_error:
            raise self.count_error
        return NS(input_tokens=5000)

    def create(self, **body):
        self.sent.append({**body, "messages": list(body["messages"])})
        item = self.replies.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


@pytest.fixture
def reference(tmp_path):
    cq.exporters.export(cq.Workplane().box(20, 10, 5), str(tmp_path / "blank.step"))
    return tmp_path / "blank.step"


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(sb, "compare", sb.compare_steps)  # same measuring, without the separate process
    async def no_wait(_):
        pass
    monkeypatch.setattr(sb.asyncio, "sleep", no_wait)


def build(tmp_path, reference, replies, solid=None, limit=3.0, solidworks=None, client=None):
    folder = tmp_path / "build"
    folder.mkdir()
    client = client or FakeClient(replies)
    solidworks = solidworks or FakeSolidWorks(solid or cq.Workplane().box(20, 10, 5))
    job = sb.Build(folder, reference, {"code": "result = 1", "plan": "block"}, model="claude-opus-5-5", api_key="sk-ant-secret",
                   max_cost_usd=limit, client_factory=client, connector=solidworks)
    job.execute()
    text = (folder / "status.json").read_text() + ((folder / "log.jsonl").read_text() if (folder / "log.jsonl").is_file() else "")
    assert "sk-ant-secret" not in text
    return json.loads((folder / "status.json").read_text()), client, solidworks, folder


def test_matching_part_is_saved_measured_and_closed(tmp_path, reference):
    status, client, solidworks, folder = build(tmp_path, reference,
        [reply(tool("add_extruded_profile", name="Body")), reply(tool("compare_with_confirmed_model")), DONE])
    assert status["state"] == "finished" and status["comparison"]["matches"] and status["summary"] == "Built the block."
    assert status["requests"] == 3 and status["tool_calls"] == 2
    assert status["cost_usd"] == pytest.approx(3 * (1000 * 4 + 100 * 20) / 1e6)
    assert solidworks.calls[-1][0] == "close_part"
    offered = {t["name"] for t in client.sent[0]["tools"]}
    assert offered == {"add_extruded_profile", "add_hole", "add_fillet", "view_part", "compare_with_confirmed_model"}
    # history only grows, so earlier thinking blocks and the cache stay valid
    assert client.sent[1]["messages"][:1] == client.sent[0]["messages"] and len(client.sent[2]["messages"]) == 5


def test_wrong_part_is_reported_with_the_place_of_the_difference(tmp_path, reference):
    status, *_ = build(tmp_path, reference, [DONE], solid=cq.Workplane().box(20, 10, 5).faces(">Z").workplane().hole(4))
    assert status["state"] == "finished" and not status["comparison"]["matches"]
    assert status["comparison"]["missing_mm3"] == pytest.approx(62.83, abs=.01)
    assert status["comparison"]["missing_at"][0]["x_y_z_ranges_mm"][:2] == pytest.approx([-2, 2], abs=.01)


@pytest.mark.parametrize("call", [tool("open_part", path="C:/secret.sldprt"), tool("save_part"), tool("add_hole", path="x"),
                                  tool("view_part", view="../x")])
def test_tools_outside_the_list_never_reach_solidworks(tmp_path, reference, call):
    status, client, solidworks, _ = build(tmp_path, reference, [reply(call), DONE])
    assert client.sent[1]["messages"][-1]["content"][0]["is_error"] and status["failed_tool_calls"] == 1
    assert [n for n, _ in solidworks.calls] == ["get_status", "new_part", "save_part", "screenshot", "export", "close_part"]


def test_cost_limit_stops_before_the_request_that_could_pass_it(tmp_path, reference):
    # Each reply costs $0.402; the worst case of a fourth request would pass $1.60.
    status, client, *_ = build(tmp_path, reference, [reply(tool("add_hole"), tokens=100_000)] * 9, limit=1.6)
    assert status["state"] == "failed" and "cost limit" in status["message"]
    assert len(client.sent) < 9 and status["cost_usd"] <= 1.6 and status["comparison"]  # what was built is still measured


def test_nothing_is_paid_when_solidworks_or_the_key_is_not_ready(tmp_path, reference):
    status, client, *_ = build(tmp_path, reference, [DONE], solidworks=FakeSolidWorks(cq.Workplane().box(1, 1, 1), running=False))
    assert status["state"] == "failed" and "No paid request" in status["message"] and not client.sent


def test_failed_free_check_sends_no_paid_request(tmp_path, reference):
    client = FakeClient([DONE], count_error=anthropic.APIConnectionError(request=None))
    status, *_ = build(tmp_path, reference, [], client=client)
    assert "No paid request was sent" in status["message"] and not client.sent


def test_dropped_requests_are_counted_at_worst_case_and_limited(tmp_path, reference):
    status, client, *_ = build(tmp_path, reference, [anthropic.APIConnectionError(request=None)] * 5)
    assert status["state"] == "failed" and len(client.sent) == 1 + sb.MAX_UNANSWERED == status["requests"]
    assert status["cost_usd"] == pytest.approx(3 * (5000 * 5 + 16000 * 20) / 1e6)


def test_truncated_reply_runs_no_tool(tmp_path, reference):
    status, _, solidworks, _ = build(tmp_path, reference, [reply(tool("add_hole"), stop="max_tokens")])
    assert status["state"] == "failed" and "add_hole" not in [n for n, _ in solidworks.calls]


def test_app_flow_needs_confirmed_model_consent_and_acceptance(tmp_path, monkeypatch):
    monkeypatch.setattr(sb, "settings", lambda: {"ANTHROPIC_API_KEY": "sk-ant-secret"})
    client = FakeClient([DONE])
    monkeypatch.setattr(anthropic, "Anthropic", client)
    with TestClient(create_app(tmp_path / "showcase"), base_url="http://127.0.0.1:8765") as web:
        headers = {"X-Showcase-Token": web.get("/api/config").json()["token"]}
        post = lambda url, body=None, **k: web.post(url, headers=headers, json=body, **k)
        made = saved_session(tmp_path / "showcase", MockProvider("enclosure"))
        prefix, review = f"/api/sessions/{made['session_id']}", made["review"]
        exact = {"revision": review["revision"], "digest": review["digest"]}
        post(prefix + "/confirm", {**exact, "confirmed": True,
             "accepted_assumptions": [a["item_id"] for a in review["interpretation"]["assumptions"]]})
        run = post(prefix + "/generate").json()["run"]
        base = f"{prefix}/exports/{run}/solidworks"
        folder = next((tmp_path / "showcase").glob(f"*/{run}"))
        monkeypatch.setattr(sb, "connect_solidworks", FakeSolidWorks(cq.importers.importStep(str(folder / "blank.step"))))
        assert web.get(base).json() == {"state": "none"}
        start = {**exact, "max_cost_usd": 3.0, "allow_api": True}
        assert post(base, {**start, "allow_api": False}).status_code == 422
        assert post(base, {**start, "max_cost_usd": 50.0}).status_code == 422
        assert post(base, {**start, "digest": "0" * 64}).status_code == 400
        assert web.post(base, json=start).status_code == 403 and not client.sent
        started = post(base, start)
        assert started.status_code == 200, started.text
        for _ in range(200):
            if (now := web.get(base).json())["state"] != "running":
                break
            time.sleep(.05)
        assert now["state"] == "finished" and now["comparison"]["matches"] and not now["accepted"], now
        part = f"{base}/{now['build_id']}"
        assert web.get(part + "/view.png").status_code == 200
        assert web.get(part + "/part.SLDPRT").status_code == 400  # not before acceptance
        assert web.get(part + "/log.jsonl").status_code == 404
        assert post(part + "/accept", {"sldprt_sha256": "0" * 64, "accepted": True}).status_code == 400
        assert post(part + "/accept", {"sldprt_sha256": now["sldprt_sha256"], "accepted": True}).json()["accepted"]
        assert web.get(part + "/part.SLDPRT").content == b"saved"
        for _ in range(100):  # the build thread ends just after it reports "finished"
            if not sb._running:
                break
            time.sleep(.05)
        # a build left "running" by a closed app is shown as stopped, not as endless
        file = folder / "solidworks" / now["build_id"] / "status.json"
        file.write_text(json.dumps({**json.loads(file.read_text()), "state": "running"}))
        assert web.get(base).json()["state"] == "failed"


def test_stop_sends_no_further_request_and_keeps_what_was_built(tmp_path, reference):
    class Stopping(FakeClient):
        def create(self, **body):
            job.stop.set()
            return super().create(**body)
    client, solidworks = Stopping([reply(tool("add_hole")), DONE]), FakeSolidWorks(cq.Workplane().box(20, 10, 5))
    (tmp_path / "build").mkdir()
    job = sb.Build(tmp_path / "build", reference, {"code": "x"}, model="claude-opus-5-5", api_key="k", max_cost_usd=3,
                   client_factory=client, connector=solidworks)
    job.execute()
    assert job.status["state"] == "failed" and "Stopped by you" in job.status["message"] and len(client.sent) == 1
    assert "add_hole" not in [n for n, _ in solidworks.calls] and job.status["comparison"]


def test_curved_part_matches_itself(tmp_path):
    egg = cq.Workplane().ellipse(6, 5).workplane(offset=9).ellipse(11, 9).workplane(offset=12).ellipse(5, 4).loft()
    for name in ("a.step", "b.step"):
        cq.exporters.export(egg, str(tmp_path / name))
    report = sb.compare_steps(tmp_path / "a.step", tmp_path / "b.step")
    assert report["matches"] and report["largest_edge_offset_mm"] < 1e-6


def test_status_can_be_read_while_a_build_keeps_writing_it(tmp_path, reference):
    import threading
    (tmp_path / "build").mkdir()
    job = sb.Build(tmp_path / "build", reference, {"code": "x"}, model="claude-opus-5-5", api_key="k", max_cost_usd=3)
    writer = threading.Thread(target=lambda: [job.save_status(requests=n) for n in range(300)])
    writer.start()
    while writer.is_alive():
        assert sb._load_status(tmp_path / "build")["state"] == "running"
    writer.join()
    assert sb._load_status(tmp_path / "build")["requests"] == 299
