import time
import json
import uuid
import logging
import argparse
import threading
from collections import defaultdict
from kafka import KafkaConsumer, KafkaProducer
from socib.config.config import LOGGING


logging.config.dictConfig(LOGGING)
logger = logging.getLogger(__name__)

FINAL_TOPIC = "agent-final"

def safe_deserializer(m):
    try:
        decoded = m.decode('utf-8')
        logger.debug(f"Raw Kafka message: '{decoded}'")
        return json.loads(decoded)
    except Exception as e:
        logger.error(f"Failed to deserialize message: {m} | Error: {e}")
        return None

class Orchestrator:
    def __init__(self,
                  bootstrap_servers: str = "localhost:29092",
                  message_topic: str = "oceanchat_messages",
                  status_topic: str = "oceanchat_status",
                  final_topic: str = "oceanchat_final",
                  timeout_secs: int = 30,
                  check_interval: int = 10,
                  response_check_interval: int = 5
                 ):
        self.state = {}
        self.id = str(uuid.uuid4())
        self.name = "orchestrator"
        self.timeout_secs = timeout_secs
        self.check_interval = check_interval
        self.response_check_interval = response_check_interval
        self.conversations = defaultdict(lambda: {
            "original_question": "",
            "history": [],
            "history_set": set(),  # (agent, response) for deduplication
            "responding_agents": set() # Names of agents that responded
        })

        self.status_consumer = KafkaConsumer(
            status_topic,
            bootstrap_servers=bootstrap_servers,
            value_deserializer=lambda m: safe_deserializer(m),
            auto_offset_reset="latest",
            group_id="orchestrator"
        )

        self.message_consumer = KafkaConsumer(
            message_topic,
            bootstrap_servers=bootstrap_servers,
            value_deserializer=lambda m: safe_deserializer(m),
            auto_offset_reset="latest",
            group_id="orchestrator"
        )

        self.message_producer = KafkaProducer(
            bootstrap_servers=bootstrap_servers,
            value_serializer=lambda m: json.dumps(m).encode('utf-8')
        )
        self.final_topic = final_topic

    def run(self):
        threads = [
            threading.Thread(target=self.listen_status),
            threading.Thread(target=self.listen_messages),
            threading.Thread(target=self.monitor_timeouts_loop),
            threading.Thread(target=self.monitor_final_responses_loop)
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

    def listen_messages(self):
        logger.info("[Orchestrator] Listening for agent status updates...")
        for msg in self.message_consumer:
            message = msg.value
            if message is None or "original_question" not in message:
                logger.warning("Message does not contain original_question")
                continue
            if message is None or "question_id" not in message:
                logger.warning("Message does not contain question_id")
                continue
            try:
                logger.debug(f"[{self.name}] Received: {message}")
                question_id = message.get("question_id")
                conv = self.conversations[question_id]
                conv["original_question"] = message.get("original_question", "")

                for entry in message.get("history", []):
                    agent = entry.get("agent")
                    response = entry.get("response")
                    key = (agent, response)
                    if agent and response and key not in conv["history_set"]:
                        conv["history"].append(entry)
                        conv["history_set"].add(key)
                        conv["responding_agents"].add(agent)  # ✅ Track contributing agent

                logger.debug(f"[Orchestrator] Updated {question_id} → agents: {conv['responding_agents']}")
            except Exception as e:
                logger.error(f"[{self.name}] Error: {e}", exc_info=True)

    def listen_status(self):
        logger.info("[Orchestrator] Listening for agent status updates...")
        for msg in self.status_consumer:
            data = msg.value
            if data.get("type") != "status":
                continue
            try:
                self.process_status(data)
            except Exception as e:
                logger.error(f"[{self.name}] Error: {e}", exc_info=True)

    def process_status(self, status_msg):
        conv_id = status_msg.get("conversation_id")  # Equal to question_id in agent messages
        process_id = status_msg.get("process_id")
        agent = status_msg.get("agent", {})
        status = status_msg.get("status")
        timestamp = status_msg.get("timestamp", time.time())

        if not conv_id or not agent:
            return

        logger.debug(f"[Orchestrator] {agent['name']} → {status} (conv_id={conv_id})")
        if not conv_id in self.state:
            self.state[conv_id] = {}
        if status != "processing":
            if process_id not in self.state[conv_id]:   # This should never happen
                self.state[conv_id][process_id] = {
                    "agent": agent,
                    "status": status,
                    "timestamp": timestamp
                }
            else:
                logger.error(f"Duplicated processing identifier {process_id} for conversation {conv_id}")
            return

        if status in ["skipped", "seen", "done"]:
            if process_id  in self.state[conv_id]:
                self.state.pop(conv_id, None)
            else:
                logger.error(f"Inconsistent status {status} for processing identifier {process_id} in conversation {conv_id}")

    def monitor_timeouts_loop(self):
        while True:
            self.check_timeouts()
            time.sleep(self.check_interval)

    def monitor_final_responses_loop(self):
        while True:
            self.send_final_conversations()
            time.sleep(self.response_check_interval)

    def check_timeouts(self):
        for conv_id, conv in self.state.items():
            now = time.time()
            remove_status = []
            if not conv:  # Skip conversations that do not have a working agent
                continue
            for process_id in conv:
                conv_proc = conv[process_id]
                conv_time = conv_proc.get("timestamp")
                if now - conv_time > self.timeout_secs:
                    remove_status.append(process_id)
            for process_id in remove_status:
                self.state[conv_id].pop(process_id)


    def send_final_conversations(self):
        # TODO: Note: it could happen that an agent sends a message or status after the final response.
        sent_conversation_ids = []
        for question_id, conversation in self.conversations.items():
            if question_id not in self.state or not self.state[question_id]:
                logger.info(f"Finalizing conversation: {question_id}")
                self.message_producer.send(self.final_topic, {
                    "question_id": question_id,
                    "original_question": conversation["original_question"],
                    "history": conversation["history"],
                    "agents": list(conversation["responding_agents"])
                })
                sent_conversation_ids.append(question_id)

        for question_id in sent_conversation_ids:
            self.conversations.pop(question_id, None)
            if question_id in self.state:
                self.state.pop(question_id)


    def update_seen_history(self, message: dict):
        question_id = message.get("question_id", "")
        if not question_id:
            return
        history= message.get("history", [])
        current_observation = set(
            (entry.get("agent"), entry.get("response"))
            for entry in history
            if "agent" in entry and "response" in entry
        )

        existing = self.seen_agent_responses.get(question_id, set())
        self.seen_agent_responses[question_id] = existing.union(current_observation)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run the Orchestrator")
    parser.add_argument("--timeout", type=int, default=30, help="Timeout in seconds for agent responses")
    parser.add_argument("--check-interval", type=int, default=10, help="Interval in seconds to check timeouts")
    parser.add_argument("--response-interval", type=int, default=5, help="Interval in seconds to check for final responses")
    args = parser.parse_args()

    orchestrator = Orchestrator(
        timeout_secs=args.timeout,
        check_interval=args.check_interval,
        response_check_interval=args.response_interval
    )
    orchestrator.run()
