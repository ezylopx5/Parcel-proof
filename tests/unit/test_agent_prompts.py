"""The agent's instructions: rules that came from real outputs."""

from parcelproof.agent.prompts import EXPLAIN_TASK


def test_suggestions_never_ask_the_customer_to_submit_the_claim_again():
    # A real run suggested "Submit the claim with the draft notice sent to the seller" after the claim was locked.
    assert "The claim is already locked and analysed" in EXPLAIN_TASK
    assert "never tell them to submit or send the claim again" in EXPLAIN_TASK
