import logging
import os
import json
import secrets
import importlib
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent
LOG_LEVEL = os.getenv('LOG_LEVEL', "WARNING")
PATH_TO_LOG = os.getenv('PATH_TO_LOG', os.path.join(BASE_DIR, "logs"))
os.makedirs(PATH_TO_LOG, exist_ok=True)

lOG_FILENAME = os.getenv('LOG_FILENAME', "scb_dc_llm_core.log")
LLM_JSON_FILE = os.getenv("LLM_JSON_CONFIG_FILE", os.path.join(BASE_DIR, "socib", "config", "llm_config.json"))

CACHE_PATH = os.getenv("CACHE_PATH", os.path.join(BASE_DIR, "socib", "cache"))
os.makedirs(CACHE_PATH, exist_ok=True)

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '%(asctime)s %(filename)s %(funcName)s %(lineno)d [%(levelname)5s]  %(message)s'
        },
        'simple': {
            'format': '%(levelname)s %(message)s'
        },
    },
    'handlers': {
        'console': {
            'level': LOG_LEVEL,
            'class': 'logging.StreamHandler',
            'formatter': 'verbose'
        },
        'root_file': {
            'level': LOG_LEVEL, # Need to stablish this level to filter messages from default loggers (?)
            'class': 'logging.FileHandler',
            'formatter': 'verbose',
            'filename': os.path.join(PATH_TO_LOG, lOG_FILENAME)
        }
    },
    'loggers': {
        'django': {
            'level': LOG_LEVEL,
            'handlers': ['root_file'],
            'propagate': False,
        }
    },
    'root': {
        'level': LOG_LEVEL,
        'handlers': ['root_file']
    }
}

SECRET_KEY = os.getenv("SECRET_KEY", secrets.token_hex(16))

# Load configuration
with open(LLM_JSON_FILE, "r") as config_file:
    LLM_CONFIG = json.load(config_file)

# Function to dynamically load tools
# def load_tools(tool_list):
#     tools = []
#     for tool_path in tool_list:
#         module_name, tool_name = tool_path.rsplit(".", 1)  # Splits "gitlab.get_projects" into ["gitlab", "get_projects"]
#         try:
#             module = importlib.import_module(f"socib.llm.tools.{module_name}")  # Dynamically import module
#             tool = getattr(module, tool_name)  # Get tool function
#             tools.append(tool)
#         except Exception as e:
#             logging.error(f"Could not load {module_name}")
#             logging.error(str(e))
#             continue
#     return tools
#
# LLM_TOOLS = load_tools(LLM_CONFIG["tools"])