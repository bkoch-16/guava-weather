
"""End-to-end conversation test against the live Guava test session.

Exercises the full forecast loop, including the regression where a follow-up
request with only a new time ("what about tomorrow night") stalled because
the agent's location re-search couldn't be resolved.

Requires Guava credentials (guava.toml) and network access; no phone call.

Run directly:  ./.venv/bin/python tests/test_conversation.py
"""
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

TURN_TIMEOUT = 90


def _run_with_timeout(target, timeout: float, session, step: str):
    thread = threading.Thread(target=target, daemon=True)
    thread.start()
    thread.join(timeout)
    if thread.is_alive():
        raise TimeoutError(
            f"Agent stalled during {step!r} (no response within {timeout}s). "
            f"Transcript so far:\n{session.get_transcript()}"
        )


def test_forecast_loop_reuses_location():
    import main

    with main.agent.test() as session:
        _run_with_timeout(session.wait_for_turn, TURN_TIMEOUT, session, "introduction")
        session.say("Hi, can I get the forecast for Long Beach California, today at noon?")
        _run_with_timeout(session.wait_for_turn, TURN_TIMEOUT, session, "first forecast")
        session.say("Long Beach in California.")
        _run_with_timeout(session.wait_for_turn, TURN_TIMEOUT, session, "location confirmation")
        # Explicit hour: a vague "tomorrow night" sometimes makes the agent
        # ask which hour is meant, which this fixed-turn script can't answer.
        session.say("What about tomorrow at 9 PM?")
        _run_with_timeout(session.wait_for_turn, TURN_TIMEOUT, session, "follow-up forecast")
        session.say("No, that's everything. Thanks!")
        _run_with_timeout(session.wait_for_end, TURN_TIMEOUT, session, "hangup")

        print(session.get_transcript())
        session.evaluate(
            pass_criteria=[
                "The agent delivered a weather forecast for Long Beach, California for today at noon.",
                "After the caller asked about tomorrow night, the agent delivered a second forecast "
                "for Long Beach without asking the caller to repeat or re-confirm the location.",
                "The agent ended the call politely after the caller said they needed nothing else.",
            ],
            fail_criteria=[
                "The agent said it could not find a location or that a location was not in its system.",
                "The agent apologized for being unable to get a forecast.",
            ],
        )


if __name__ == "__main__":
    test_forecast_loop_reuses_location()
    print("PASSED")