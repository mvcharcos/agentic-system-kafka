#!/usr/bin/env python3 
# -*- coding: utf-8 -*-

import argparse
import sys
import os
import logging
import inspect
import profile

import coloredlogs

from datetime import timedelta
from timeit import default_timer as timer
from pathlib import Path
from filelock import Timeout, FileLock

from dotenv import load_dotenv

from langchain.prompts import ChatPromptTemplate 
from langchain_core.output_parsers.string.StrOutputParser

from langchain_huggingface import HuggingFacePipeline
from langchain_huggingface.llms import HuggingFacePipeline
from transformers import AutoModelForCausalLM, AutoTokenizer, pipeline

###########################################################################
## FUNCTIONS 
###########################################################################
def example_helloworld_langchain ():
    logging.debug("[example_helloworld_langchain] entering method")

    prompt = ChatPromptTemplate.from_messages(
        [
            ("system", "You are well-known export of LLM application development."),
            ("user", "{input}")
        ]
    )
    output_parser = StrOutputParser()
    chain = prompt | llm | output_parser
    answer = chain.invoke({"input": "how can langsmith help with testing?"})
    logging.debug("[example_helloworld_langchain] answer: {}".format(answer))

def example_helloworld_huggingface ():
    logging.debug("[example_helloworld_huggingface] entering method")

    model_id = "gpt2"
    tokenizer = AutoTokenizer.from_pretrained(model_id)
    model = AutoModelForCausalLM.from_pretrained(model_id)
    pipe = pipeline("text-generation", model=model, tokenizer=tokenizer, max_new_tokens=10)
    pipe = HuggingFacePipeline(pipeline=pipe)

    prompt = ChatPromptTemplate.from_messages(
        [
            ("system", "You are well-known export of LLM application development."),
            ("user", "{input}")
        ]
    )
    output_parser = StrOutputParser()
    chain = prompt | pipe | output_parser
    
    answer = chain.invoke({"input": "how can langsmith help with testing?"})
    logging.debug("[example_hello_langchain] answer: {}".format(answer))

###########################################################################
## MAIN 
###########################################################################

def main():
    logging.debug("[main] entering method")

    main_start = timer()

    main_home = Path("{}{}.socib-llm".format(str(Path.home()), os.sep))
    main_home.mkdir(parents=True, exist_ok=True)
    main_home = str(main_home)
    
                     
    main_lock_file = "{}{}socib-llm.lock".format(main_home, os.sep)
    main_lock = FileLock(main_lock_file)
    try:
        with main_lock.acquire(timeout=5):
            main_pid_file = open("{}{}socib-llm.pid".format(main_home, os.sep), 'w')
            main_pid_file.write(str(os.getpid()))
            main_pid_file.close()

            load_dotenv()

            os.remove("{}{}socib-llm.pid".format(main_home, os.sep))
    except Timeout:
        logging.warning("[main] Another instance(PID: {}) of this application currently holds the lock.".format(os.getpid()))
    finally:
        main_end = timedelta(seconds=timer() -main_start)
        logging.info("[main] g process tooks {} to complete".format(main_end)) 

if __name__ == "__main__":
    logging.basicConfig(level=logging.DEBUG)
    coloredlogs.install(level=logging.DEBUG)

    main()
