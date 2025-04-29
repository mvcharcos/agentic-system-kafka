import os
import uuid
import faiss
import pickle
import logging.config
from typing import List, Dict
from langchain.docstore.document import Document
from langchain.vectorstores import FAISS
from langchain.embeddings import HuggingFaceEmbeddings
from langchain_google_genai import ChatGoogleGenerativeAI
from socib.llm.agents.agent import BaseAgent

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

LTM_PATH = "memory_agent_ltm.faiss"
LTM_TEXTS = "memory_agent_texts.pkl"
EMBED_MODEL = "sentence-transformers/all-MiniLM-L6-v2"

class ShortTermMemoryManager:
    def __init__(self):
        self.memory: Dict[str, List[str]] = {}  # conversation_id -> list of exchanges

    def add_exchange(self, conversation_id: str, exchange: str):
        if conversation_id not in self.memory:
            self.memory[conversation_id] = []
        self.memory[conversation_id].append(exchange)

    def get_memory(self, conversation_id: str) -> List[str]:
        return self.memory.get(conversation_id, [])

    def clear_memory(self, conversation_id: str):
        if conversation_id in self.memory:
            del self.memory[conversation_id]

class MemoryAgent(BaseAgent):
    def __init__(self):
        super().__init__(name="active_memory_agent")
        self.embedding_model = HuggingFaceEmbeddings(model_name=EMBED_MODEL)
        self.ltm_index, self.memory_texts = self.load_memory()
        self.stm = ShortTermMemoryManager()

    def relevance_checker(self, message):
        original_question = message.get("original_question", "")
        conversation_id = message.get("question_id", str(uuid.uuid4()))
        response_so_far = message.get("latest_response", "")

        # Step 1: Check STM first
        stm_hits = self.find_relevant_in_stm(original_question, self.stm.get_memory(conversation_id))
        context = original_question + " " + response_so_far
        ltm_hits = self.search_ltm(context, k=2)

        memory_hits_combined = []
        if stm_hits:
            logger.info("STM relevance triggered.")
            memory_hits_combined.append(stm_hits)
        if ltm_hits:
            memory_hits_combined.append(ltm_hits)

        if not memory_hits_combined:
            return False

        message["memory_hits"] = "\n".join(memory_hits_combined)

        prompt = f"""
You are a relevance-checking agent.
The user question and partial context is:
{context}

Memory fragments retrieved:
{message['memory_hits']}

Is any of this information likely relevant to improve the answer? Reply '__SKIP__' if not.
"""
        response = self.llm.invoke(prompt)
        reply = response.content.strip() if hasattr(response, 'content') else str(response).strip()
        return reply != "__SKIP__"

    def handle_message(self, message: dict):
        original_question = message.get("original_question", "")
        conversation_id = message.get("question_id", str(uuid.uuid4()))
        working_context = message.get("working_context", "")
        response_so_far = message.get("latest_response", "")
        memory_hits = message.get("memory_hits", "")

        full_context = f"Question: {original_question}\nContext: {working_context}\nResponse so far: {response_so_far}"

        if not memory_hits:
            memory_hits = self.search_ltm(full_context)

        if not memory_hits:
            return None

        prompt = f"""
You are a memory reasoning agent. Here is the current reasoning context:
{full_context}

You recall the following relevant memory fragments:
{memory_hits}

Based on these memories, provide complementary knowledge or point out anything missing or inconsistent. If nothing is relevant, respond with '__SKIP__'.
"""

        result = self.llm.invoke(prompt)
        reply = result.content.strip() if hasattr(result, 'content') else str(result).strip()

        return None if reply == "__SKIP__" else reply

    def find_relevant_in_stm(self, query: str, exchanges: List[str]) -> str:
        for ex in exchanges[-5:]:  # Only search recent N
            if any(word.lower() in ex.lower() for word in query.split()):
                return ex
        return None

    def update_seen_history(self, message: dict):
        super().update_seen_history(message)

        conversation_id = message.get("question_id", str(uuid.uuid4()))
        history = message.get("history", [])
        if history:
            for entry in history:
                combined_text = f"{entry.get('agent', 'unknown')}: {entry.get('response', '')}"
                self.stm.add_exchange(conversation_id, combined_text)

    def periodic_memory_consolidation(self):
        for conv_id, exchanges in self.stm.memory.items():
            summary_text = "\n".join(exchanges)
            self.add_to_memory(summary_text)
        logger.info("Consolidated STM to LTM.")

    def search_ltm(self, context: str, k=3) -> str:
        docs = self.ltm_index.similarity_search(context, k=k)
        return "\n".join([doc.page_content for doc in docs]) if docs else ""

    def load_memory(self):
        if os.path.exists(LTM_PATH) and os.path.exists(LTM_TEXTS):
            index = FAISS.load_local(LTM_PATH, self.embedding_model)
            with open(LTM_TEXTS, "rb") as f:
                texts = pickle.load(f)
            return index, texts
        else:
            return FAISS.from_documents([], self.embedding_model), []

    def add_to_memory(self, text: str):
        doc = Document(page_content=text)
        self.ltm_index.add_documents([doc])
        self.memory_texts.append(text)
        self.save_memory()

    def save_memory(self):
        self.ltm_index.save_local(LTM_PATH)
        with open(LTM_TEXTS, "wb") as f:
            pickle.dump(self.memory_texts, f)

if __name__ == "__main__":
    agent = MemoryAgent()
    agent.connect_streaming()
    agent.start_llm()
    agent.run_agent(use_memory=False)
