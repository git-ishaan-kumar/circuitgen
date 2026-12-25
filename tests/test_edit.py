import io
import json
from copy import deepcopy
from unittest.mock import Mock

import pytest

from circuitgen import ai
from circuitgen._edit import EditProposalError, EditValidationError, propose_edit
from circuitgen.engine import CircuitError


@pytest.fixture
def original():
    return {
        "components": [
            {"id": "R1", "type": "resistor", "value": "1k"},
            {"id": "X1", "type": "custom", "value": "example", "pins": ["in", "out"]},
        ],
        "nets": [
            {"name": "SIGNAL", "pins": ["R1.a", "X1.in"]},
            {"name": "RETURN", "pins": ["R1.b", "X1.out"]},
        ],
    }


def proposal(*operations):
    return json.dumps({"version": 1, "operations": operations})


def edit(netlist, provider="gemini"):
    return propose_edit(netlist, "Change the resistor in this circuit.",
                        provider=provider, model="test-model", api_key="test")


@pytest.mark.parametrize(("provider", "adapter"), [
    ("gemini", "_gemini"), ("anthropic", "_anthropic"), ("openai", "_openai_compatible"),
])
def test_value_edit_preserves_original_and_custom_pin_metadata(monkeypatch, original, provider, adapter):
    request = Mock(return_value=proposal({"op": "set_value", "id": "R1", "value": "220 Ω"}))
    monkeypatch.setattr(ai, adapter, request)
    before = deepcopy(original)
    result = edit(original, provider)
    assert result.netlist["components"][0]["value"] == "220 Ω"
    assert result.netlist["components"][1] == original["components"][1]
    assert result.netlist["nets"] == original["nets"]
    assert [change.reference for change in result.changes] == ["R1"]
    assert result.changes[0].before["value"] == "1k"
    assert result.electrical_report is not None
    result.netlist["components"][1]["pins"].clear()
    assert original == before
    request.assert_called_once()
    assert request.call_args.kwargs["edit"] is True
    assert "test" not in request.call_args.args[0]


def test_add_remove_and_rewire(monkeypatch, original):
    monkeypatch.setattr(ai, "_gemini", Mock(return_value=proposal(
        {"op": "remove_component", "id": "X1"},
        {"op": "add_component", "component": {"id": "C1", "type": "capacitor", "value": "10 nF"}},
        {"op": "set_net_pins", "name": "SIGNAL", "pins": ["C1.a", "R1.a"]},
        {"op": "remove_net", "name": "RETURN"},
        {"op": "add_net", "name": "GROUND", "pins": ["C1.b", "R1.b"]},
    )))
    result = edit(original)
    assert result.netlist["nets"] == [
        {"name": "SIGNAL", "pins": ["R1.a", "C1.a"]},
        {"name": "GROUND", "pins": ["C1.b", "R1.b"]},
    ]
    assert [(c.entity, c.reference) for c in result.changes] == [
        ("component", "C1"), ("component", "X1"),
        ("net", "GROUND"), ("net", "RETURN"), ("net", "SIGNAL"),
    ]


@pytest.mark.parametrize(("response", "error"), [
    ("not JSON", EditProposalError),
    ('{"version":1,"version":1,"operations":[]}', EditProposalError),
    (proposal({"op": "set_value", "id": "R1", "value": "2k", "extra": 0}), EditProposalError),
    (proposal({"op": "remove_component", "id": "R1"},
              {"op": "set_value", "id": "R1", "value": "2k"}), EditProposalError),
    (proposal({"op": "set_value", "id": "R2", "value": "2k"}), EditValidationError),
    (proposal({"op": "remove_component", "id": "R1"}), EditValidationError),
    (proposal({"op": "set_net_pins", "name": "SIGNAL", "pins": ["R1.fake"]}), EditValidationError),
    (" " * 65537, EditProposalError),
])
def test_rejected_proposals_leave_original_intact(monkeypatch, original, response, error):
    request = Mock(return_value=response)
    monkeypatch.setattr(ai, "_gemini", request)
    before = deepcopy(original)
    with pytest.raises(error):
        edit(original)
    assert original == before
    request.assert_called_once()


def test_noop_and_member_reordering(monkeypatch, original):
    monkeypatch.setattr(ai, "_gemini", Mock(side_effect=[
        proposal(),
        proposal({"op": "set_net_pins", "name": "SIGNAL", "pins": ["X1.in", "R1.a"]}),
    ]))
    for _ in range(2):
        result = edit(original)
        assert result.changes == ()
        assert result.netlist == original
        assert result.netlist is not original


def test_timeout_is_propagated_without_retry(monkeypatch, original):
    timeout = ai.ProviderRequestError("timeout", transient=True, kind="timeout")
    request = Mock(side_effect=timeout)
    monkeypatch.setattr(ai, "_gemini", request)
    with pytest.raises(ai.ProviderRequestError) as caught:
        edit(original)
    assert caught.value is timeout
    request.assert_called_once()


def test_invalid_input_does_not_contact_provider(monkeypatch, original):
    request = Mock()
    monkeypatch.setattr(ai, "_gemini", request)
    with pytest.raises(CircuitError):
        edit({})
    with pytest.raises(ValueError, match="byte limit"):
        propose_edit(original, "x" * 4097)
    request.assert_not_called()


def test_gemini_edit_uses_json_mode_and_bounded_transport(monkeypatch, original):
    output = proposal({"op": "set_value", "id": "R1", "value": "220 ohms"})
    body = json.dumps({"candidates": [{"content": {"parts": [{"text": output}]}}]}).encode()
    response = io.BytesIO(body)
    read = Mock(wraps=response.read)
    response.read = read
    urlopen = Mock(return_value=response)
    monkeypatch.setattr(ai.urllib.request, "urlopen", urlopen)
    assert edit(original).netlist["components"][0]["value"] == "220 ohms"
    config = json.loads(urlopen.call_args.args[0].data)["generationConfig"]
    assert config == {"temperature": 0, "responseMimeType": "application/json"}
    read.assert_called_once_with(1024 * 1024 + 1)


def test_edit_transport_rejects_oversized_body(monkeypatch, original):
    response = io.BytesIO(b" " * (1024 * 1024 + 2))
    monkeypatch.setattr(ai.urllib.request, "urlopen", Mock(return_value=response))
    with pytest.raises(ai.ProviderRequestError, match="too large") as caught:
        edit(original)
    assert caught.value.kind == "bad_response"
