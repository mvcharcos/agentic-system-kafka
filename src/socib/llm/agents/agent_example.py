from socib.llm.agents.agent import BaseAgent
from langchain_core.tools import tool
import logging


class DummyAgent(BaseAgent):
    def __init__(self):
        super().__init__(name="DummyAgent")


@tool
def get_dummy_data() -> str:
    """Returns a simple dummy data string."""
    logging.debug("[get_dummy_data] Called")
    return "This is some dummy data."

@tool
def echo_question(question: str) -> str:
    """Echoes back the user question."""
    logging.debug(f"[echo_question] Called with question: {question}")
    return f"You asked: {question}"



if __name__ == "__main__":
    agent = DummyAgent()
    agent.connect(
        bootstrap_servers="localhost:29092",
        consume_topic="agent-input",
        produce_topic="agent-output"
    )
    agent.start_llm()  # make sure LLM_KEY is in your env
    agent.run()
