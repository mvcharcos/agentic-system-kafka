import os
import json
import time
import inspect
import logging
import importlib
from kafka import KafkaConsumer, KafkaProducer
from langchain_core.tools import Tool
from abc import ABC, abstractmethod
from langchain.agents import initialize_agent
from langchain.agents import AgentType
from langchain.memory import ConversationBufferMemory, ConversationSummaryMemory
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import HumanMessage, AIMessage
from langchain.prompts import PromptTemplate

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

class BaseAgent (ABC):

    def __init__(self, name):
        self.name = name

    # @abstractmethod
    # def todo (self): pass

    def run(self, use_memory: bool = True):
        if not self.llm_agent:
            logging.error("LLM agent was not initialized")
            return

        logging.info(f"[{self.name}] Listening for messages...")
        self.use_memory = use_memory

        for message in self.listen():
            try:
                logging.debug(f"[{self.name}] Received: {message}")
                if not self.relevance_checker(message):
                    logging.debug(f"[{self.name}] Skipping message (not relevant)")
                    continue

                improved = self.handle_message(message)
                if improved:
                    logging.info(f"[{self.name}] Responding with improvement")
                    self.send({
                        "original_question": message["original_question"],
                        "latest_response": improved,
                        "history": message.get("history", []) + [{
                            "agent": self.name,
                            "timestamp": time.time(),
                            "response": improved
                        }]
                    })
            except Exception as e:
                logging.error(f"[{self.name}] Error: {e}", exc_info=True)

    def connect(self, bootstrap_servers: str, consume_topic: str, produce_topic: str):
        self.consumer = KafkaConsumer(
            consume_topic,
            bootstrap_servers=bootstrap_servers,
            value_deserializer=lambda m: json.loads(m.decode('utf-8')),
            auto_offset_reset='earliest',
            group_id='agent-group'
        )
        self.producer = KafkaProducer(
            bootstrap_servers=bootstrap_servers,
            value_serializer=lambda m: json.dumps(m).encode('utf-8')
        )
        self.produce_topic = produce_topic


    def listen(self):
        for msg in self.consumer:
            yield msg.value

    def send(self, message: dict):
        self.producer.send(self.produce_topic, message)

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

    def create_conversation_prompt(self):
        if len(self.memory.chat_memory.messages) > self.llm_memory_length:  # Summarize if too long
            self.summary_memory.save_context(
                {"input": self.memory.chat_memory.messages[-1 * self.llm_memory_length].content},
                {"output": self.memory.chat_memory.messages[-1 * self.llm_memory_length + 1].content},
            )
            self.memory.chat_memory.messages = self.summary_memory.chat_memory.messages
        full_conversation = "\n".join([msg.content for msg in self.memory.chat_memory.messages])
        return full_conversation

    def relevance_checker(self, message: dict) -> bool:
        original = message.get("original_question", "")
        latest = message.get("latest_response", "")

        prompt_template = (
            "You are an intelligent agent with access to tools. "
            "Based on your capabilities, decide whether you can meaningfully improve the current answer.\n\n"
            "User question:\n\"{user_question}\"\n\n"
            "Current response:\n\"{latest_response}\"\n\n"
            "Only respond with a helpful improvement if you can. Otherwise, say '__SKIP__'."
        )

        prompt = prompt_template.format(
            user_question=original,
            latest_response=latest
        )
        response = self.llm_agent.run(prompt)

        return response.strip() != "__SKIP__"


    def handle_message(self, message):

        original = message.get("original_question", "")
        latest = message.get("latest_response", "")
        prompt = PromptTemplate(
            input_variables=["query"],
            template="""
            You are an intelligent agent with access tools. Answer the user's question accurately and concisely.
            Only return the final answer with no extra formatting.
            Previous Conversation:\n{full_conversation}\n\n
            
            New Question: {user_question}
            Response:
            """
        )
        if self.use_memory:
            if self.memory_data:
                self.memory.chat_memory.messages = self.memory_data
            full_conversation = self.create_conversation_prompt()
            question = prompt.format(user_question=original, full_conversation=full_conversation)
        else:
            question = message
        response = self.llm_agent.run(question)
        return response

    def load_tools(self):
        """Automatically loads all tools from the module where the child class is defined."""
        # Get the module where this agent (child class) is defined
        module = importlib.import_module(self.__class__.__module__)

        self.agent_tools = []
        for name, obj in inspect.getmembers(module):
            if isinstance(obj, Tool):
                self.agent_tools.append(obj)

