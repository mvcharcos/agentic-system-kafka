import os
import json
import time
import uuid
import inspect
import logging.config
import importlib
from kafka import KafkaConsumer, KafkaProducer
from langchain_core.tools import Tool, BaseTool
from abc import ABC, abstractmethod
from langchain.agents import initialize_agent
from langchain.agents import AgentType
from langchain.memory import ConversationBufferMemory, ConversationSummaryMemory
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import HumanMessage, AIMessage
from langchain.prompts import PromptTemplate
from socib.config.config import LOGGING

logging.config.dictConfig(LOGGING)
logger = logging.getLogger(__name__)

"""
Kafka messages
{
  "original_question": "What is the CI/CD status of ERDDAP?",
  "latest_response": "ERDDAP has a CI/CD level of 0.67.",
  "history": [
    {"agent": "GitlabAgent", "response": "..."},
    {"agent": "AnotherAgent", "response": "..."}
  ]
}
"""

def safe_deserializer(m):
    try:
        decoded = m.decode('utf-8')
        logger.debug(f"Raw Kafka message: '{decoded}'")
        return json.loads(decoded)
    except Exception as e:
        logger.error(f"Failed to deserialize message: {m} | Error: {e}")
        return None


class BaseAgent (ABC):

    def __init__(self, name):
        self.name = name
        self.id = str(uuid.uuid4())
        self.llm_agent = None
        self.seen_agent_responses = {}  # key: question → set of (agent, response)
        self.agent_running = False

    # @abstractmethod
    # def todo (self): pass

    def run_agent(self, use_memory: bool = True):
        if not self.llm_agent:
            logger.error("LLM agent was not initialized. Use start_llm to start method LLM agent.")
            return
        self.agent_running = True
        logger.info(f"[{self.name}] Listening for messages...")
        self.use_memory = use_memory

        for message in self.listen():
            process_id = ""
            if message is None or "original_question" not in message:
                logger.warning("Message does not contain original_question")
                continue
            if message is None or "question_id" not in message:
                logger.warning("Message does not contain question_id")
                continue
            try:
                logger.debug(f"[{self.name}] Received: {message}")
                if "sender" in message:
                    if "id" in message["sender"] and message["sender"]["id"] == self.id:
                        logger.debug(f"Skipping message that I just sent")
                        continue
                    if "name" in message["sender"] and message["sender"]["name"] == self.name:
                        logger.debug(f"Skipping message from a similar agent")
                        continue

                process_id = self.send_status(message, "processing")
                # Skip if this message contains no new info
                if self.is_history_already_seen(message):
                    logger.debug(f"[{self.name}] Skipping redundant message")
                    self.send_status(message, "seen", process_id=process_id)
                    continue
                if not self.relevance_checker(message):
                    logger.debug(f"[{self.name}] Skipping message (not relevant)")
                    self.send_status(message, "skipped", process_id=process_id)
                    self.update_seen_history(message)
                    continue

                improved = self.handle_message(message)
                if improved:
                    logger.info(f"[{self.name}] Responding with improvement")
                    self.send_message({
                        "question_id": message.get("question_id", ""),
                        "original_question": message["original_question"],
                        "latest_response": improved,
                        "sender": {"name": self.name, "id": self.id},
                        "history": message.get("history", []) + [{
                            "agent": self.name,
                            "timestamp": time.time(),
                            "response": improved
                        }]
                    })
                    self.send_status(message, "processed", process_id=process_id)
                    # Merge in the newly seen history
                    self.update_seen_history(message)
                    # Add the current response
                    if message["question_id"]:
                        self.seen_agent_responses[message["question_id"]].add((self.name, improved))

            except Exception as e:
                if process_id:
                    self.send_status(message, "error", process_id=process_id)
                logger.error(f"[{self.name}] Error: {e}", exc_info=True)

    def connect_streaming(self,
                          bootstrap_servers: str = "localhost:29092",
                          message_topic: str = "oceanchat_messages",
                          status_topic: str = "oceanchat_status"):
        self.consumer = KafkaConsumer(
            message_topic,
            bootstrap_servers=bootstrap_servers,
            value_deserializer=lambda m: safe_deserializer(m),
            auto_offset_reset='latest',
            group_id= f"agent-group-{self.name}"
        )
        self.producer = KafkaProducer(
            bootstrap_servers=bootstrap_servers,
            value_serializer=lambda m: json.dumps(m).encode('utf-8')
        )
        self.message_topic = message_topic
        self.status_topic = status_topic

    def listen(self):
        logger.info(f"[{self.name}] Waiting for messages on Kafka topic...")
        try:
            for msg in self.consumer:
                logger.info(f"[{self.name}] Received raw Kafka message: {msg}")
                yield msg.value
        except Exception as e:
            logger.error(f"[{self.name}] Error while consuming: {e}", exc_info=True)

    def send_message(self, message: dict):
        self.producer.send(self.message_topic, message)

    def send_status(self, message: dict, status: str, process_id: str = str(uuid.uuid4())):
        to_be_sent = {
                      "type": "status",
                      "status": status,
                      "agent": {"name": self.name, "id": self.id},
                      "conversation_id": message.get("question_id", "unknown"),
                      "process_id": process_id,
                      "timestamp": time.time()
                    }
        self.producer.send(self.status_topic, to_be_sent)
        return process_id

    def start_llm(self,
                  llm_model = "gemini-2.0-flash-lite-preview-02-05",
                  llm_temperature = 0.7,
                  llm_agent_type = "STRUCTURED_CHAT_ZERO_SHOT_REACT_DESCRIPTION",
                  llm_memory_length = 5
                  ):
        self.llm_model = llm_model
        self.llm_temperature = llm_temperature
        self.llm_agent_type = llm_agent_type
        self.llm_memory_length = llm_memory_length

        # Initialize  [Gemini Model](https://ai.google.dev/gemini-api/docs/models/gemini)
        key = os.environ.get("LLM_KEY")
        if not key:
            raise ValueError("Missing LLM_KEY environment variable.")

        self.llm = ChatGoogleGenerativeAI(
            model=self.llm_model,
            google_api_key=key,
            temperature=self.llm_temperature
        )

        self.memory = ConversationBufferMemory(memory_key="chat_history", return_messages=True)
        self.memory_data = None
        self.summary_memory = ConversationSummaryMemory(llm=self.llm, memory_key="summary", return_messages=True)
        self.load_tools()

        self.llm_agent = initialize_agent(
            self.agent_tools,
            self.llm,
            agent=getattr(AgentType, self.llm_agent_type),
            verbose=True,
            memory=self.memory
        )

    def create_conversation_from_agent_memory(self):
        if len(self.memory.chat_memory.messages) > self.llm_memory_length:  # Summarize if too long
            self.summary_memory.save_context(
                {"input": self.memory.chat_memory.messages[-1 * self.llm_memory_length].content},
                {"output": self.memory.chat_memory.messages[-1 * self.llm_memory_length + 1].content},
            )
            self.memory.chat_memory.messages = self.summary_memory.chat_memory.messages
        full_conversation = "\n".join([msg.content for msg in self.memory.chat_memory.messages])

        # TODO: eventually add a global memory to persist knowledge across runs (e.g. RAG, vector DB) but that’s a separate layer.

        return full_conversation

    def relevance_checker(self, message: dict) -> bool:
        if (message is None or
                "original_question" not in message):
            return False
        user_question = message.get("original_question", "")
        latest_response = message.get("latest_response", "")
        formatted_history = ""
        history = self.build_combined_history(message)
        if history:
            formatted_history = "Previous Contributions:" + "\n".join(f"- {entry['agent']}: {entry['response']}" for entry in history)

        prompt_latest_response = f"Current response:\n{latest_response}\n" if latest_response else ""

        # TODO: It is not building correctly the available tools so it does not find anything relevant ever.
        available_tools = "\n".join(f"- {tool.name}: {tool.description}" for tool in self.agent_tools)

        prompt = f"""
        You are an intelligent agent with access to the following specialized tools:
        {available_tools}

        You are reviewing an existing answer to a user question.
        Your task is to decide whether you can provide a more helpful or complete response **based only on the tools and data available to you.**

        If you believe you **cannot** improve the current answer using your available tools or context, respond only with '__SKIP__'.

        Never speculate. Never respond if more information is needed. Only respond if you can **directly** improve the answer based on your capabilities.

        User Question:
        {user_question}

        {prompt_latest_response}
        
        {formatted_history}
        """

        response = self.llm.invoke(prompt)
        # Extract the string from the AIMessage object
        if hasattr(response, 'content'):
            response_text = response.content.strip()
        else:
            response_text = str(response).strip()

        return response_text != "__SKIP__"

    def build_combined_history(self, message: dict) -> list:
        """Merge message['history'] and locally seen_agent_responses (deduplicated)."""
        history_from_message = message.get("history", [])

        if "question_id" in message and message["question_id"]:
            seen = self.seen_agent_responses.get(message["question_id"], set())
            history_from_seen = [{"agent": agent, "response": response} for agent, response in seen]
        else:
            return history_from_message

        # Deduplicate by agent + response
        all_history = {
            (entry["agent"], entry["response"]): entry
            for entry in history_from_message + history_from_seen
            if "agent" in entry and "response" in entry
        }

        return list(all_history.values())

    def handle_message(self, message):
        original = message.get("original_question", "")
        latest = message.get("latest_response", "")
        exchange_conversation = message.get("history", [])

        # But instead of relying only on that message, use all you've seen:
        all_seen_responses = set()
        if "question_id" in message and message["question_id"]:
            all_seen_responses = self.seen_agent_responses.get(message["question_id"], set())

        exchange_section = ""
        if all_seen_responses:
            exchange_section = "This is what other agents have said:\n"
            for agent, response in sorted(all_seen_responses):
                exchange_section += f"- {agent}: {response}\n"

        memory_conversation = ""
        if self.use_memory:
            if self.memory_data:
                self.memory.chat_memory.messages = self.memory_data
            memory_conversation = self.create_conversation_from_agent_memory()

        # Build dynamic sections
        memory_section = f"This is what I know from previous conversations:\n{memory_conversation}\n\n" if memory_conversation else ""

        # Build final prompt manually
        full_prompt = f"""
        You are an intelligent agent with access tools. Answer the user's question accurately and concisely.
        Only return the final answer with no extra formatting.
        {memory_section}{exchange_section}
        New Question: {original}
        Response:
        """

        logger.debug(f"[{self.name}] Final prompt sent to LLM:\n{full_prompt.strip()}")

        response = self.llm_agent.run(full_prompt.strip())
        return response

    def load_tools(self):
        """Automatically loads all tools from the module where the child class is defined."""
        # Get the module where this agent (child class) is defined
        module = importlib.import_module(self.__class__.__module__)

        self.agent_tools = []
        for name, obj in inspect.getmembers(module):
            if isinstance(obj, BaseTool):  # Matches Tool, StructuredTool, etc.
                self.agent_tools.append(obj)
                logger.debug(f"[load_tools] Loaded tool: {obj.name}")

    def normalize_history(self, history: list) -> set:
        """Convert history list into a set of (agent, response) pairs for comparison."""
        return set(
            (entry.get("agent"), entry.get("response"))
            for entry in history
            if "agent" in entry and "response" in entry
        )

    def is_history_already_seen(self, message: dict) -> bool:
        question_id = message.get("question_id", "")
        current_history = self.normalize_history(message.get("history", []))

        if not current_history or not question_id:
            return False

        seen = self.seen_agent_responses.get(question_id, set())

        # If current history is fully contained in what we've already seen, skip it
        return current_history.issubset(seen)

    def update_seen_history(self, message: dict):
        question_id = message.get("question_id", "")
        if not question_id:
            return
        current_observation = self.normalize_history(message.get("history", []))

        existing = self.seen_agent_responses.get(question_id, set())
        self.seen_agent_responses[question_id] = existing.union(current_observation)


