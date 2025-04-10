import time
import json
import logging
import argparse
import threading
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
        self.seen_agent_responses = {}
        self.timeout_secs = timeout_secs
        self.check_interval = check_interval
        self.response_check_interval = response_check_interval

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
                # TODO: merge the message to the seen_agent_responses dictionary to get the most complete of the responses.
                self.seen_agent_responses[message.get("question_id")] = message

            except Exception as e:
                logger.error(f"[{self.name}] Error: {e}", exc_info=True)

    def listen_status(self):
        logger.info("[Orchestrator] Listening for agent status updates...")
        for msg in self.status_consumer:
            data = msg.value
            if data.get("type") != "status":
                continue

            self.process_status(data)
            self.cleanup_expired_conversations()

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
        now = time.time()
        remove_status = []
        for conv_id, conv in self.state.items():
            conv_time = conv.get("timestamp")
            if now - conv_time > self.timeout_secs:
                remove_status.append(conv_id)
        for conv_id in remove_status:
            self.state.pop(conv_id)


    def send_final_conversations(self):
        # TODO: Note: it could happen that an agent sends a message or status after the final response.
        for question_id, message in self.seen_agent_responses.items():
            if question_id not in self.state or not self.state[question_id]:
                self.message_producer.send(self.final_topic, {
                    "question_id": question_id,
                    "original_question": message["original_Question"],
                    "history": message["history"]
                })
                self.seen_agent_responses.pop(question_id, None)
                if question_id in self.state:
                    self.state.pop(question_id)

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
