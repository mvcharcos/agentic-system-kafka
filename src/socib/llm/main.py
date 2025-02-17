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
#from langchain.llms import FakeLLM

###########################################################################
## FUNCTIONS 
###########################################################################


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

            #load_dotenv()
            print(os.environ.get("GOOGLE_GEMINI_KEY"))
            fake_llm = FakeLLM(responses=["Hello"])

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
