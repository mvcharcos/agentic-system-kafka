import os
import re
import json
from flask import Flask, render_template, request, jsonify, session
from flask_session import Session
from langchain.agents import initialize_agent
from langchain.agents import AgentType
from langchain.memory import ConversationBufferMemory, ConversationSummaryMemory
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import HumanMessage, AIMessage
from langchain.prompts import PromptTemplate
from socib.config.config import SECRET_KEY, LLM_TOOLS, LLM_CONFIG
from socib.llm.tools.gitlab_agent import GitlabAgent

MAX_CHAT_HISTORY = os.environ.get("MAX_CHAT_HISTORY",5)  # Number of messages exchanged
GitlabAgent.instance()

# Initialize  [Gemini Model](https://ai.google.dev/gemini-api/docs/models/gemini)
llm = ChatGoogleGenerativeAI(
    model=LLM_CONFIG["llm_model"],
    google_api_key=os.environ.get("GOOGLE_GEMINI_KEY", default="CREATE_ENV_VAR_GOOGLE_GEMINI_KEY"),
    temperature=LLM_CONFIG["temperature"]
)

# ✅ NEW: Force Gemini to output structured responses
prompt = PromptTemplate(
    input_variables=["query"],
    template="""
    You are a GitLab chatbot assistant. Answer the user's question accurately and concisely.
    Only return the final answer with no extra formatting.
    Previous Conversation:\n{full_conversation}\n\n
    New Question: {user_question}
    Response:
    """
)

memory = ConversationBufferMemory(memory_key="chat_history", return_messages=True)
summary_memory = ConversationSummaryMemory(llm=llm, memory_key="summary", return_messages=True)

agent = initialize_agent(
    LLM_TOOLS,
    llm,
    agent=getattr(AgentType, LLM_CONFIG["agent_type"]),
    verbose=True,
    memory=memory
)

app = Flask(__name__)
app.config['SECRET_KEY'] = SECRET_KEY
app.config["SESSION_TYPE"] = "filesystem"
Session(app)

def serialize_messages(messages):
    """Convert LangChain messages to JSON-serializable format."""
    return [{"type": type(msg).__name__, "content": msg.content} for msg in messages]

def deserialize_messages(messages_json):
    """Convert JSON-serialized messages back into LangChain message objects."""
    message_objects = []
    for msg in messages_json:
        if msg["type"] == "HumanMessage":
            message_objects.append(HumanMessage(content=msg["content"]))
        elif msg["type"] == "AIMessage":
            message_objects.append(AIMessage(content=msg["content"]))
    return message_objects

def create_conversation_prompt():
    if len(memory.chat_memory.messages) > MAX_CHAT_HISTORY:  # Summarize if too long
        summary_memory.save_context(
            {"input": memory.chat_memory.messages[-1*MAX_CHAT_HISTORY].content},
            {"output": memory.chat_memory.messages[-1*MAX_CHAT_HISTORY + 1].content},
        )
        memory.chat_memory.messages = summary_memory.chat_memory.messages
    full_conversation = "\n".join([msg.content for msg in memory.chat_memory.messages])
    return full_conversation

def extract_real_questions(chat_history):
    """Extract only the user's real questions from chat history."""
    extracted_history = []
    for msg in chat_history:
        if msg["type"] == "HumanMessage":
            # Extract only the user question (removing 'Previous Conversation:' part)
            match = re.search(r"New Question:\s*(.*?)\s*Response:", msg["content"], re.DOTALL)
            real_question = match.group(1).strip() if match else msg["content"]
            extracted_history.append({"type": "HumanMessage", "content": real_question})
        elif msg["type"] == "AIMessage":
            extracted_history.append(msg)  # Keep AI responses unchanged
    return extracted_history

@app.route("/")
def index():
    # Retrieve chat history from session
    chat_history = session.get("chat_memory", [])

    # ✅ Extract real user questions before sending to the UI
    cleaned_chat_history = extract_real_questions(chat_history)

    return render_template("index_llm.html", chat_history=json.dumps(cleaned_chat_history, ensure_ascii=False))

@app.route("/chat", methods=["POST"])
def chat():
    user_input = request.json["message"]

    # Restore previous memory if available
    memory_data = session.get("chat_memory", None)
    if memory_data:
        memory.chat_memory.messages = deserialize_messages(memory_data)  # Restore past messages
    #full_conversation = "\n".join([msg.content for msg in memory.chat_memory.messages])
    full_conversation = create_conversation_prompt()
    question = prompt.format(user_question=user_input, full_conversation=full_conversation)
    bot_response = agent.run(question)
    # Store message in memory
    memory.chat_memory.add_user_message(user_input)
    memory.chat_memory.add_ai_message(bot_response)

    # Save conversation history
    session["chat_memory"] = serialize_messages(memory.chat_memory.messages)  # Store in session
    return jsonify({"response": bot_response})

@app.route("/reset_chat", methods=["POST"])
def reset_chat():
    """Clears the chat memory."""
    session.pop("chat_memory", None)
    return jsonify({"message": "Chat reset successful!"})

if __name__ == "__main__":
    app.run(debug=True)
