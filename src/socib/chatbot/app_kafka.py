import os
import json
import uuid
import logging
import eventlet
eventlet.monkey_patch()

from flask import Flask, render_template, request, session, jsonify
from flask_session import Session
from flask_socketio import SocketIO, emit
from kafka import KafkaProducer, KafkaConsumer
from socib.config.config import SECRET_KEY

logging.basicConfig(level=logging.INFO)  # TODO: import from config.py

# --- Flask setup ---
app = Flask(__name__)
app.config['SECRET_KEY'] = SECRET_KEY
app.config["SESSION_TYPE"] = "filesystem"
Session(app)
socketio = SocketIO(app, manage_session=False)


# --- Kafka setup ---
KAFKA_BOOTSTRAP_SERVER = os.getenv("KAFKA_BOOTSTRAP_SERVER", "localhost:29092")
producer = KafkaProducer(
    bootstrap_servers=KAFKA_BOOTSTRAP_SERVER,
    value_serializer=lambda m: json.dumps(m).encode("utf-8")
)

consumer = KafkaConsumer(
    "agent-final",
    bootstrap_servers=KAFKA_BOOTSTRAP_SERVER,
    value_deserializer=lambda m: json.loads(m.decode("utf-8")),
    auto_offset_reset="latest",
    group_id="flask-ui"
)

# --- Routes ---
@app.route("/")
def index():
    session["conversation_id"] = str(uuid.uuid4())
    session["chat_history"] = []
    return render_template("index_kafka.html")


@app.route("/chat", methods=["POST"])
def chat():
    user_input = request.json["message"]
    conversation_id = session["conversation_id"]

    # Save user message
    session["chat_history"].append({"from": "user", "message": user_input})

    kafka_message = {
        "conversation_id": conversation_id,
        "original_question": user_input,
        "latest_response": "",
        "history": []
    }

    producer.send("agent-input", kafka_message)
    producer.flush()
    return {"status": "sent"}

# It's usually there for one of these reasons:
# Debugging: Helps you see when a user connects
# Future auth: You might check tokens or session info
# Assign rooms/sessions: In multi-user setups, bind socket to user
# Welcome message or ping: Send a message to the frontend on connect
@socketio.on("connect")
def handle_connect():
    logging.info("Client connected")

# Binding a socket to a user or session
# Could be use to logs and echoe the session ID
@socketio.on("join")
def handle_join(data):
    logging.info(f"Client joined room: {session['conversation_id']}")
    emit("joined", {"conversation_id": session["conversation_id"]})


# --- Kafka response loop in background ---
@socketio.on("start_listening")
def start_listening():
    def listen_for_responses():
        for msg in consumer:
            data = msg.value
            if data.get("conversation_id") == session["conversation_id"]:
                logging.info("Response received for this session")
                session["chat_history"].append({"from": "agent", "message": data["latest_response"]})
                emit("response", {"message": data["latest_response"]}, room=request.sid)

    socketio.start_background_task(target=listen_for_responses)


@app.route("/reset_chat", methods=["POST"])
def reset_chat():
    """Clears the chat memory."""
    session.pop("chat_memory", None)
    return jsonify({"message": "Chat reset successful!"})


if __name__ == "__main__":
    PORT = int(os.environ.get("FLASK_PORT", 5000))
    socketio.run(app, debug=True, port=PORT)