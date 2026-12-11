"""B34: a DANGEROUS escalation pattern ("sudo su", then rm) that did not happen is simply no match.
Reporting it as a 'broken workflow' told users "Destructive command after sudo su" for any `rm`."""
from shellmate.agents.command_chain import CommandChainAgent

ESCALATION = {
    "name": "dangerous_sudo_escalation",
    "sequence": [{"pattern": "sudo su", "required": True}, {"pattern": "(rm|del|DROP|truncate)", "dangerous": True}],
    "risk_if_detected": "CRITICAL",
    "description": "Destructive command after sudo su",
}
NORMAL_WORKFLOW = {
    "name": "add_then_commit",
    "sequence": [{"pattern": "git add", "required": True}, {"pattern": "git commit"}],
    "risk_if_detected": "LOW",
    "description": "Commit after add",
}


def _match(pattern, history, current):
    agent = CommandChainAgent.__new__(CommandChainAgent)
    return agent._match_pattern(pattern, [{"command": c} for c in history], current)


def test_a_destructive_command_without_the_escalation_is_not_reported_at_all():
    assert _match(ESCALATION, [], "rm -rf ./build")["type"] == "no_match"
    assert _match(ESCALATION, ["ls", "git status"], "rm -rf ./build")["type"] == "no_match"


def test_the_real_escalation_is_still_detected():
    res = _match(ESCALATION, ["ls", "sudo su"], "rm -rf /var/www")
    assert res["type"] == "dangerous_escalation" and res["previous_command"] == "sudo su"


def test_a_missing_step_of_a_normal_workflow_is_still_a_broken_workflow():
    assert _match(NORMAL_WORKFLOW, [], "git commit -m x")["type"] == "broken_workflow"
    assert _match(NORMAL_WORKFLOW, ["git add ."], "git commit -m x")["type"] == "expected_workflow"


def test_every_shipped_dangerous_pattern_is_quiet_for_a_plain_command():
    import yaml
    from pathlib import Path
    import shellmate

    data = yaml.safe_load((Path(shellmate.__file__).parent / "agents" / "chain_patterns.yaml").read_text(encoding="utf-8"))
    patterns = data["patterns"] if isinstance(data, dict) else data
    agent = CommandChainAgent.__new__(CommandChainAgent)
    for p in patterns:
        if p.get("risk_if_detected") == "CRITICAL":
            last = p["sequence"][-1]["pattern"]
            probe = {"rm": "rm -rf ./x", "chmod": "chmod -R 777 ./x"}.get(last.strip("()").split("|")[0], None)
            if probe:
                res = agent._match_pattern(p, [], probe)
                assert res["type"] != "broken_workflow", f"{p['name']} reports a broken workflow for {probe!r}"
