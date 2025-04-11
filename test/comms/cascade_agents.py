from socib.llm.agents.agent import BaseAgent
from socib.llm.agents.orchestrator import Orchestrator
from kafka import KafkaProducer
import threading
import time
import json
import uuid

# This test should work as follows:
# Agent	Trigger             Condition	                                What it does
# AgentAlpha	            Responds to the original question	        Starts the cascade
# AgentBravo	            Responds only if AgentAlpha has responded	Adds insight to Alpha’s response
# AgentCharlie	            Responds only if AgentBravo has responded	Adds another layer
# AgentAlpha & AgentBravo	Respond again to AgentCharlie's message	    One final improvement if relevant


KAFKA_BOOTSTRAP_SERVER = "localhost:29092"
TOPIC = "oceanchat_messages"


class CascadeAgent(BaseAgent):
    def __init__(self, name, responses_to=[]):
        super().__init__(name)
        self.responses_to = responses_to
        self.order_iterations = ["start", "iteration1", "iteration2", "iteration3"]

    def start_llm(self,
                  llm_model="gemini-2.0-flash-lite-preview-02-05",
                  llm_temperature=0.7,
                  llm_agent_type="STRUCTURED_CHAT_ZERO_SHOT_REACT_DESCRIPTION",
                  llm_memory_length=5
                  ):
        self.llm_agent = "fake"

    def relevance_checker(self, message: dict) -> bool:
        print(f"Agent {self.name} received message {message['latest_response']} for question {message['question_id']}")
        return message.get('latest_response') in self.responses_to

    def handle_message(self, message: dict) -> str:
        print(f"Agent {self.name} processing message {message['latest_response']} for question {message['question_id']}")
        latest_response = message.get('latest_response')
        if latest_response in self.order_iterations:
            index = self.order_iterations.index(latest_response)
            next_response = self.order_iterations[index + 1] if index + 1 < len(self.order_iterations) else None
            print(f"Agent {self.name} processed message {message['latest_response']} for question {message['question_id']}")
            return next_response
        print("It should not get here")
        return ""


# --- Custom handler override to simulate revisits ---
class AgentAlpha(CascadeAgent):
    def __init__(self):
        super().__init__("alpha", responses_to=["start", "iteration2"])


# --- Custom handler override to simulate revisits ---
class AgentBeta(CascadeAgent):
    def __init__(self):
        super().__init__("beta", responses_to=["iteration1", "iteration2"])


# --- Custom handler override to simulate revisits ---
class AgentDelta(CascadeAgent):
    def __init__(self):
        super().__init__("delta", responses_to=["iteration1"])


if __name__ == "__main__":
    def launch_orchestrator():
        orchestrator = Orchestrator()
        orchestrator.run()

    threading.Thread(target=launch_orchestrator, name="Orchestrator").start()
    print("Orchestrator running and listening to new messages.")

    def launch(agent_instance):
        agent_instance.connect_streaming()
        agent_instance.start_llm()
        agent_instance.run_agent()

    # Instantiate agents
    alpha = AgentAlpha()
    beta = AgentBeta()
    delta = AgentDelta()

    agents = [alpha, beta, delta]

    # Launch each agent in a separate thread
    for agent in agents:
        thread = threading.Thread(target=launch, args=(agent,))
        thread.start()
    print("Dummy agents alpha, beta and delta were triggered.")

    print("Waiting for all agents to be running...")
    while not all(agent.agent_running for agent in agents):
        time.sleep(0.2)

    print("All agents are running. Proceeding with test.")

    producer = KafkaProducer(
        bootstrap_servers=KAFKA_BOOTSTRAP_SERVER,
        value_serializer=lambda m: json.dumps(m).encode('utf-8')
    )
    user_id = "e4844c7f-1b79-499a-a98e-10e858ca275f"
    question_id = str(uuid.uuid4())
    print(f"Question id is {question_id}")
    # Create a test message
    message = {
        "question_id": question_id,
        "original_question": "What is the CI/CD status of ERDDAP?",
        "latest_response": "start",
        "history": [],
        "sender": {
            "name": "user",
            "id": user_id
        },
        "timestamp": time.time()
    }

    # Send it
    print("Sending a message with latest_response='start' to initiate cascade.")
    producer.send(TOPIC, message)
    producer.flush()

