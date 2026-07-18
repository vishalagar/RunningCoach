from types import SimpleNamespace

from app.agent import loop


class _FakeResponses:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return self.responses.pop(0)


def test_tool_continuations_retain_the_coach_instructions(monkeypatch):
    first = SimpleNamespace(
        id="response-1",
        output=[SimpleNamespace(
            type="function_call",
            name="get_current_plan",
            arguments="{}",
            call_id="call-1",
        )],
    )
    second = SimpleNamespace(id="response-2", output=[])
    responses = _FakeResponses([first, second])
    client = SimpleNamespace(responses=responses)
    monkeypatch.setattr(loop.tools, "dispatch_tool", lambda *args, **kwargs: {"plan": None})

    user = SimpleNamespace(coach_personality="steady")
    result = loop._run_tool_loop(client, "gpt-5.6-luna", user, object(), object(), "state snapshot")

    assert result is second
    assert len(responses.calls) == 2
    assert responses.calls[1]["previous_response_id"] == "response-1"
    assert responses.calls[1]["instructions"] == responses.calls[0]["instructions"]
