#!/bin/bash

# Usage:
#   ./send_kafka_message.sh '{"original_question": "your question here", "latest_response": "", "history": []}'

# Exit if no message is provided
if [ -z "$1" ]; then
  echo "Usage: $0 '<json_message>'"
  exit 1
fi

# JSON message from first argument
MESSAGE=$1

# Kafka container name
KAFKA_CONTAINER="kafka"

# Kafka topic and broker
KAFKA_TOPIC="oceanchat"
KAFKA_BROKER="localhost:9092"

# Send the message
printf "%s\n" "$MESSAGE" | docker exec -i "$KAFKA_CONTAINER" \
  kafka-console-producer \
    --broker-list "$KAFKA_BROKER" \
    --topic "$KAFKA_TOPIC"
