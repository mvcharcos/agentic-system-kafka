#!/usr/bin/env python3 
# -*- coding: utf-8 -*-
import json
import logging
import os

import requests

from typing import Optional

from langchain_core.tools import tool

#https://pypi.org/project/pylertalertmanager/
from alertmanager import AlertManager
from alertmanager import Alert

from socib.llm.annotations import singleton

TEMPLATE_ALERT = {
    "labels": {
        "alertname": "Alert Name",
        "instance": "Alert Instance",
        "severity": "Severity (critical | warning |...)"
    },
    "annotations": {
        "summary": "Alert Description",
        "description": "Alert Description",
        "info": "Alert Info",
        "test_annotation": "this is a test annotation"
    }
}

@singleton
class AlertManagerTool (object):
    """
    TODO doc
    """

    def __init__(self):
        logging.debug("[AlertManagerTool] entering method")
        self.url = os.environ.get("ALERTMANAGER_URL", default="CREATE_ENV_VAR_ALERTMANAGER_URL") 
        self.client = AlertManager(host=self.url)

    def get_alerts (self):
        logging.debug("[AlertManagerTool::get_alerts] entering method")
        value = None
        try:
            data = self.client.get_alerts()
        except Exception as e:
            logging.error(f"[AlertManagerTool::metrics] error: {e}")

        return value
    
    def post_alert (self, alertBODY=None):
        logging.debug("[AlertManagerTool::post_alert] entering method")
        value = None
        try:
            data = self.client.post_alerts(Alert.from_dict(alertBODY))
        except Exception as e:
            logging.error(f"[AlertManagerTool::metrics] error: {e}")

        return value

@tool
def get_alerts () -> str:
    """
    Return all metrics that SOCIB alertmanager provides. For each alert return name, severity and description
    """
    logging.debug("[get_alerts] entering method")
    
    ALERTS = [] 
    for a in AlertManagerTool.instance().get_alerts():
        ALERTS.append("Metric '{}' of type '{}' represents {}".format(m['name'], m['type'], m['description'].lower()))
    return '\n'.join(ALERTS)

@tool
def post_alert (alert: str) -> str:
    """
    Create a new alert in SOCIB alertmanager and return state description about new alert
    """
    logging.debug("[post_alert] entering method")