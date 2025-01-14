#!/usr/bin/env python3 
# -*- coding: utf-8 -*-

import logging
import os

import coloredlogs
from openai import OpenAI

from datetime import datetime, timedelta
from timeit import default_timer as timer

from dotenv import load_dotenv

load_dotenv()
OpenAI.api_key = os.environ["OPENAI_API_KEY"]
client = OpenAI()

def examples_hello_world ():
    logging.debug("[examples_hello_world] entering method")
    response = client.completions.create(
        model="babbage-002",
        prompt="How is going your day?",
        temperature=0.7,
        max_tokens=3,
        top_p=1,
        frequency_penalty=0,
        presence_penalty=0)
    logging.debug("[examples_hello_world] {}".format(response))

def examples_embeddings ():
    logging.debug("[examples_embeddings] entering method")
    response = client.embeddings.create(
        model="text-embedding-ada-002",
        input="How is going your day?",)
    logging.debug("[examples_embeddings] {}".format(response))

def examples_moderation ():
    logging.debug("[examples_moderation] entering method")
    response = client.moderations.create(
        model="text-moderation-stable",
        input="How is going your day?",)
    logging.debug("[examples_moderation] {}".format(response))

def examples_chat_singleturn (): 
    logging.debug("[examples_chat_singleturn] entering method")
    response = client.chat.completions.create(
        model="gpt-3.5-turbo",
        messages=[
            {"role": "user", "content": "The roses are red"}
        ]
    )
    logging.debug("[examples_chat_singleturn] {}".format(response))

def examples_chat_multiple_turn (): 
    logging.debug("[examples_chat_multipleturn] entering method")
    response = client.chat.completions.create(
        model="gpt-3.5-turbo",
        messages=[
            {"role": "system", "content": "you are a navy seal"},
            {"role": "user", "content": "What is the best programming language?"},
            {"role": "assistant", "content": "It depends of the purpose. If you are a baby, maybe javascript ;-)"},
            {"role": "user", "content": "What are saying!!! I am a man and assembler are my mother tongue. What is the best programming language?"},
        ]
    )
    logging.debug("[examples_chat_multipleturn] {}".format(response))

def main (): 
    logging.debug("[main] entering method")

    main_start = timer()
    try:    
        #examples_hello_world()
        #examples_embeddings()
        #examples_chat_singleturn()
        examples_chat_multiple_turn()
    except Exception as e:
        logging.warning("[main] something was wrong ({})".format(e))
    finally:
        main_end = timedelta(seconds=timer()-main_start)
        logging.info("[main] process tooks {} to complete".format(main_end))

if __name__ == "__main__":
    logging.basicConfig(level=logging.DEBUG)
    coloredlogs.install(level=logging.DEBUG)

    main()