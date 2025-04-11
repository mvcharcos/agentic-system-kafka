import json
import uuid
import time
from kafka import KafkaProducer

KAFKA_BOOTSTRAP_SERVER = "localhost:29092"
TOPIC = "oceanchat_messages"

producer = KafkaProducer(
    bootstrap_servers=KAFKA_BOOTSTRAP_SERVER,
    value_serializer=lambda m: json.dumps(m).encode('utf-8')
)

user_id = "e4844c7f-1b79-499a-a98e-10e858ca275f"
# Create a test message
message = {
    "question_id": str(uuid.uuid4()),
    "original_question": "How many documents I have in my drive?",
    "latest_response": "",
    "history": [],
    "sender": {
        "name": "user",
        "id": user_id
    },
    "timestamp": time.time()
}
message1 = {
    "question_id": str(uuid.uuid4()),
    "original_question": "Could you provide the content of the document of id 1QFKgp1v7plPznGUx51lnIskoCCuP4IcoZbJb6q2Cvhw?",
    "latest_response": "",
    "history": [],
    "sender": {
        "name": "user",
        "id": user_id
    },
    "timestamp": time.time()
}

# Send it
producer.send(TOPIC, message)
producer.flush()
print(f"Message sent to topic '{TOPIC}':\n{json.dumps(message, indent=2)}")
