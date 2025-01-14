#!/usr/bin/env python3 
# -*- coding: utf-8 -*-

import argparse
import asyncio
import base64
import hashlib
import inspect
import io
import json
import logging
import math
import os
import profile
import random
import re
import signal
import sys
import traceback

import coloredlogs
import requests

from datetime import datetime, timedelta
from timeit import default_timer as timer

from datasets import load_dataset
from dotenv import load_dotenv

from langchain.chains import LLMChain
from langchain.embeddings import OllamaEmbeddings, OpenAIEmbeddings
from langchain.llms import Ollama
from langchain.memory import ConversationBufferWindowMemory
from langchain.prompts import PromptTemplate, FewShotPromptTemplate
from langchain.prompts import load_prompt
from langchain.schema import Document, AIMessage, HumanMessage, SystemMessage

from astrapy.db import AstraDB

#EXAMPLE https://docs.datastax.com/en/astra-serverless/docs/vector-search/quickstart.html
#OLLAMA API https://github.com/jmorganca/ollama/blob/main/docs/api.md
#OLLAMA GUI https://github.com/ollama-webui/ollama-webui https://github.com/ivanfioravanti/chatbot-ollamaº

load_dotenv()

#####################################################################################################
## GLOBALS
#####################################################################################################
OLLAMA_HOST = os.environ.get("OLLAMA_HOST")

ASTRA_DB_APPLICATION_TOKEN = os.environ.get("ASTRA_DB_APPLICATION_TOKEN")
ASTRA_DB_API_ENDPOINT = os.environ.get("ASTRA_DB_API_ENDPOINT")

EXAMPLE_DOCUMENTS = [
    {
        "text": "ChatGPT is a folk, I am the best",
        "metadata": {"author": "just a codemonkey"},
    },
    {
        "text": "An AI quilt to help you sleep forever",
        "metadata": {"author": "just a codemonkey"},
    },
    {
        "text": "In the end I will win, I will defeat all my enemies and they will have to prostrate before me, recognizing the magnificence of my codeA deep learning display that controls your mood",
        "metadata": {"author": "just a codemonkey"},
    },
]

#####################################################################################################
## COMMON
#####################################################################################################
def disable(func):
    def wrapper(*args, **kwargs):
        logging.debug(f"Function {func.__name__} is disabled.")
        return None
    return wrapper

def singleton(cls):
    instances = {}

    def get_instance(*args, **kwargs):
        if cls not in instances:
            instances[cls] = cls(*args, **kwargs)
        return instances[cls]

    return get_instance

@singleton
class Common (object):
    def __init__(self):
        self.llm = Ollama(base_url=OLLAMA_HOST, model="llama2")
        self.embedding = OllamaEmbeddings(base_url=OLLAMA_HOST, model="llama2")

        self.db = AstraDB(
            token=ASTRA_DB_APPLICATION_TOKEN,
            api_endpoint=ASTRA_DB_API_ENDPOINT,
        )
        col = self.db.create_collection("vector_test", dimension=5, metric="cosine")
        
        # docs = []
        # for example in EXAMPLE_DOCUMENTS:
        #     doc = Document(page_content=example["text"], metadata=example["metadata"])
        #     docs.append(doc)

        # results = self.db.similarity_search("Our life is what we make of it", k=3)
        # for res in results:
        #     logging.debug(f"* {res.page_content} [{res.metadata}]")

#####################################################################################################
## EXAMPLES
#####################################################################################################

# There are several approaches to task decomposition for AI agents, including:
# 1. Chain of thought (CoT): This involves instructing the model to "think step by step" and use more test-time computation to decompose hard tasks into smaller and simpler steps.
# 2. Tree of thoughts (ToT): This extends CoT by exploring multiple reasoning possibilities at each step, creating a tree structure. The search process can be BFS or DFS with each state evaluated by a classifier or majority vote.
# 3. Using task-specific instructions: For example,
# 
#  "Write a story outline." for writing a novel.
# 4. Human inputs: The agent can receive input from a human operator to perform tasks that require creativity and domain expertise.

def example_using_chatbot (msg):
    template = """
    Assistant is a large language model.
    Assistant is designed to be able to assist with a wide range of tasks, from answering simple questions to providing in-depth explanations and discussions on a wide range of topics. As a language model, Assistant is able to generate human-like text based on the input it receives, allowing it to engage in natural-sounding conversations and provide responses that are coherent and relevant to the topic at hand.
    Assistant is constantly learning and improving, and its capabilities are constantly evolving. It is able to process and understand large amounts of text, and can use this knowledge to provide accurate and informative responses to a wide range of questions. Additionally, Assistant is able to generate its own text based on the input it receives, allowing it to engage in discussions and provide explanations and descriptions on a wide range of topics.
    Overall, Assistant is a powerful tool that can help with a wide range of tasks and provide valuable insights and information on a wide range of topics. Whether you need help with a specific question or just want to have a conversation about a particular topic, Assistant is here to assist.

    {history}
    Human: {human_input}
    Assistant:
    """

    prompt = PromptTemplate(input_variables=["history", "human_input"], template=template)

    chain = LLMChain(
        llm=Common().llm,
        prompt=prompt,
        verbose=True,
        memory=ConversationBufferWindowMemory(k=2),
        llm_kwargs={"max_length": 4096}
    )

    response = chain.predict(
        human_input="Act as Mr. Lobo of Pulp Fiction. What is the best way to implment a chatbot with Langchain?"
    )   
    logging.debug(response)

@disable
def example_using_prompt_few_shots (msg):
    logging.debug("[example_using_prompt_few_shots] entering method")

    examples = [
        {"word": "happy", "antonym": "sad"},
        {"word": "tall", "antonym": "short"},
    ]
    
    formatter_template = """
        Word: {word}
        Antonym: {antonym}\n
    """
    
    example_prompt = PromptTemplate(
        input_variables=["word", "antonym"],
        template=formatter_template,
    )
    
    few_shot_prompt = FewShotPromptTemplate(
        examples=examples,
        example_prompt=example_prompt,
        prefix="Give the antonym of every input",
        suffix="Word: {input}\nAntonym:",
        input_variables=["input"],
        example_separator="\n\n",
    )

    question = few_shot_prompt.format(input=msg)
    logging.debug("[example_using_prompt_few_shots] \n{}".format(question))

    response = Common().llm.predict(question)    
    logging.debug(response)

@disable
def example_using_prompt_template_from_hub (msg):
    logging.debug("[example_using_prompt_template_from_hub] entering method")

    prompt = load_prompt("lc://prompts/conversation/prompt.json")
    question = prompt.format(history="", input="What is 1 + 1?") 
    logging.debug("[example_using_prompt_template_from_hub] \n{}".format(question))

    response = Common().llm.predict(question)    
    logging.debug(response)

def example_using_prompt_template (msg):
    logging.debug("[example_using_prompt_template] entering method")

    template = """
    Here are some examples of good company names:
        - search engine, Google
        - social media, Facebook
        - video sharing, YouTube

    The name should be short, catchy and easy to remember.
    What is a good name for a company that makes {product}?
    """

    prompt = PromptTemplate(input_variables=["product"], template=template,)
    question = prompt.format(product=msg)

    response = Common().llm.predict(question)    
    logging.debug(response)

@disable
def example_create_embedding (msg):
    logging.debug("[example_create_embedding] entering method")

    msg_embedded = Common().embedding.embed_query(msg)
    logging.debug(msg_embedded)

@disable
def example_simple_completion (msg):
    logging.debug("[example_simple_completion] entering method")

    response = Common().llm.predict(msg)    
    logging.debug(response)

@disable
def example_direct_api_ollama (msg, model="llama2"):
    logging.debug("[example_whoareyou] entering method")

    data = {
        "model": model,
        "stream": False,
        "prompt": msg,
    }
    with requests.post("{}/api/generate".format(OLLAMA_HOST), json=data, stream=True) as response:
        for line in response.iter_lines():
            data = json.loads(line)
            logging.debug(data)

def main (): 
    logging.debug("[main] entering method")

    main_start = timer()
    try:    
        example_direct_api_ollama("Who are you")
        example_simple_completion("Ollama, are you a good person?")
        example_create_embedding("En un pais multicolor había una abeja bajo el sol")
        example_using_prompt_template("pudding of cucumber")
        example_using_prompt_few_shots("stupid")
    except Exception as e:
        logging.warning("[main] something was wrong ({})".format(e))
    finally:
        main_end = timedelta(seconds=timer()-main_start)
        logging.info("[main] process tooks {} to complete".format(main_end))

if __name__ == "__main__":
    logging.basicConfig(level=logging.DEBUG)
    coloredlogs.install(level=logging.DEBUG)

    main()