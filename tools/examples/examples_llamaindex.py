#!/usr/bin/env python3 
# -*- coding: utf-8 -*-

import logging
import os
import sys

import coloredlogs
import chromadb
import tiktoken

from datetime import datetime, timedelta
from timeit import default_timer as timer
from operator import itemgetter

from transformers import AutoTokenizer

from llama_index.core import load_index_from_storage
from llama_index.core import Settings
from llama_index.core import SimpleDirectoryReader
from llama_index.core import StorageContext
from llama_index.core import VectorStoreIndex
from llama_index.core.node_parser import SentenceSplitter
from llama_index.core.llms import ChatMessage
from llama_index.core.tools import FunctionTool
from llama_index.core.tools import QueryEngineTool
from llama_index.llms.ollama import Ollama
from llama_index.vector_stores.chroma import ChromaVectorStore


from llama_index.llms.openai import OpenAI
from llama_index.core.agent import ReActAgent

HOME_PATH = os.path.dirname(os.path.abspath(str(sys.modules['__main__'].__file__)))
DATA_PATH = "{}/data".format(HOME_PATH)
STORE_PATH = "{}/store".format(HOME_PATH)

def example_helloworld (): 
    logging.debug("[example_helloworld] entering method")

    if not os.path.exists(STORE_PATH) or 0 == len(os.listdir(STORE_PATH)):
        documents = SimpleDirectoryReader(DATA_PATH).load_data()
        index = VectorStoreIndex.from_documents(documents)
        index.storage_context.persist(persist_dir=STORE_PATH)
    else:
        storage_context = StorageContext.from_defaults(persist_dir=STORE_PATH)
        index = load_index_from_storage(storage_context)


    query_engine = index.as_query_engine()
    response = query_engine.query("What did the author do growing up?")
    logging.debug("[example_helloworld] {}".format(response))

def example_rag_with_stages (): 
    logging.debug("[example_rag_with_stages] entering method")

    def stage_loading (): 
        logging.debug("[stage_loading] entering method")
    
    def stage_indexing (): 
        logging.debug("[stage_indexing] entering method")

    def stage_storing (): 
        logging.debug("[stage_storing] entering method")

    def stage_querying (): 
        logging.debug("[stage_querying] entering method")

    def stage_evaluating (): 
        logging.debug("[stage_evaluating] entering method")

    Settings.chunk_size = 512

    index = VectorStoreIndex.from_documents(
    documents, transformations=[SentenceSplitter(chunk_size=512)]

    chroma_client = chromadb.PersistentClient()
    chroma_collection = chroma_client.create_collection("quickstart")
    vector_store = ChromaVectorStore(chroma_collection=chroma_collection)
    storage_context = StorageContext.from_defaults(vector_store=vector_store)

    documents = SimpleDirectoryReader("data").load_data()
    index = VectorStoreIndex.from_documents(
        documents, storage_context=storage_context
    )
    query_engine = index.as_query_engine()
    response = query_engine.query("What did the author do growing up?")
    print(response)

    documents = SimpleDirectoryReader("data").load_data()
    index = VectorStoreIndex.from_documents(documents)
    query_engine = index.as_query_engine(similarity_top_k=5)
    response = query_engine.query("What did the author do growing up?")
    print(response)

    Settings.llm = Ollama(model="mistral", request_timeout=60.0)

    # Local settings
    index.as_query_engine(llm=Ollama(model="mistral", request_timeout=60.0))

    documents = SimpleDirectoryReader("data").load_data()
    index = VectorStoreIndex.from_documents(documents)
    query_engine = index.as_query_engine(response_mode="tree_summarize")
    response = query_engine.query("What did the author do growing up?")
    print(response)

    documents = SimpleDirectoryReader("data").load_data()
    index = VectorStoreIndex.from_documents(documents)
    query_engine = index.as_query_engine(streaming=True)
    response = query_engine.query("What did the author do growing up?")
    response.print_response_stream()

    documents = SimpleDirectoryReader("data").load_data()
    index = VectorStoreIndex.from_documents(documents)
    query_engine = index.as_chat_engine()
    response = query_engine.chat("What did the author do growing up?")
    print(response)

    response = query_engine.chat("Oh interesting, tell me more.")
    print(response)

    Settings.tokenizer = AutoTokenizer.from_pretrained("HuggingFaceH4/zephyr-7b-beta")

    llm = Ollama(model="llama2", request_timeout=30.0)
    resp = llm.complete("Who is Paul Graham?")

    messages = [
        ChatMessage(
            role="system", content="You are a pirate with a colorful personality"
        ),
        ChatMessage(role="user", content="What is your name"),
    ]
    resp = llm.chat(messages)

    response = llm.stream_complete("Who is Paul Graham?")
    for r in response:
        print(r.delta, end="")

    
)

def example_agent (): 
    logging.debug("[example_agent] entering method")

    # define sample Tool
    def multiply(a: int, b: int) -> int:
        """Multiply two integers and returns the result integer"""
        return a * b


    multiply_tool = FunctionTool.from_defaults(fn=multiply)
    llm = OpenAI(model="gpt-3.5-turbo-0613")
    agent = ReActAgent.from_tools([multiply_tool], llm=llm, verbose=True)

    query_engine_tools = [
        QueryEngineTool(
            query_engine=sql_agent,
            metadata=ToolMetadata(
                name="sql_agent", description="Agent that can execute SQL queries."
            ),
        ),
    ]

    agent = ReActAgent.from_tools(query_engine_tools, llm=llm, verbose=True)


def main (): 
    logging.debug("[main] entering method")

    main_start = timer()

    for example in [
        example_helloworld,
        example_rag_with_stages,
        ]:
        example_start = timer()
        try:
            example()
        except Exception as e:
            logging.warning("[main] something was wrong ({})".format(e))
        finally:
            example_end = timedelta(seconds=timer()-example_start)
            logging.info("[main] process {} tooks {} sg. to complete".format(example.__name__, example_end.seconds))

    main_end = timedelta(seconds=timer()-main_start)
    logging.info("[main] process tooks {} to sg. complete".format(main_end.seconds))

if __name__ == "__main__":
    logging.basicConfig(level=logging.DEBUG)
    coloredlogs.install(level=logging.DEBUG)

    main()