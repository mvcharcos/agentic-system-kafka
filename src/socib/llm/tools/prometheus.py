#!/usr/bin/env python3 
# -*- coding: utf-8 -*-

import logging
import os

import requests

from typing import Optional

from langchain_core.tools import tool
from prometheus_api_client import PrometheusConnect

from socib.llm.annotations import singleton

@singleton
class PrometheusTool (object):
    """
    TODO doc
    """

    def __init__(self):
        logging.debug("[PrometheusTool] entering method")
        self.url = os.environ.get("PROMETHEUS_URL", default="CREATE_ENV_VAR_PROMETHEUS_URL") 
        self.client = PrometheusConnect(url =self.url, disable_ssl=False)

        self.prometheus_metrics = {}
        self.prometheus_labels = {}

    @property
    def metrics (self, force_update=False):
        try:
            if not self.prometheus_metrics or force_update:
                #data = self.client.all_metrics()
                #logging.debug(f"[PrometheusTool::metrics] {data}")
                response = self.client._session.get(
                    "{0}/api/v1/targets/metadata".format(self.url),
                    verify=self.client._session.verify,
                    headers=self.client.headers,
                    params=None,
                    auth=self.client.auth,
                    cert=self.client._session.cert,
                    timeout=self.client._timeout,
                )
                if response.status_code == 200:
                    for d in response.json()["data"]:
                        for s in ["container_", "node_", "process_", "machine_", "monitor_"]:
                            if d['metric'].startswith(s) and 'unknown' != d['type']:
                                logging.debug(f"[PrometheusTool::metrics] {d}")
                                self.prometheus_metrics[d['metric']] = {
                                    "name": d['metric'],
                                    "type": d['type'],
                                    "description": d['help'],
                                    "unit": d['unit'],
                                }
                else:
                    logging.warning(f"[PrometheusTool::metrics] api connection error: {response.status_code}")
        except Exception as e:
            logging.error(f"[PrometheusTool::metrics] error: {e}")
            self.prometheus_metrics = {}

        return self.prometheus_metrics
    
    @property
    def labels (self, force_update=False):
        try:
            if not self.prometheus_labels or force_update:
                data = self.client.get_label_names()
                logging.debug(f"[PrometheusTool::metrics] {data}")
        except Exception as e:
            logging.error(f"[PrometheusTool::metrics] error: {e}")
            self.prometheus_labels = {}

        return self.prometheus_labels

    def get_metric_value (self, metric_name=None, label_config={}):
        logging.debug("[PrometheusTool::get_metric_value] entering method")
        value = None
        try:
            data = self.client.get_current_metric_value(metric_name=metric_name, label_config=label_config)
        except Exception as e:
            logging.error(f"[PrometheusTool::metrics] error: {e}")

        return value
    
    def do_query (self, query=None):
        logging.debug("[PrometheusTool::do_query] entering method")
        value = None
        try:
            value = self.client.custom_query(query=query)
        except Exception as e:
            logging.error(f"[PrometheusTool::metrics] error: {e}")

        return value
    

@tool
def get_metrics () -> str:
    """Return all metrics that SOCIB prometheus provides. For each metrics return name, type and description"""
    logging.debug("[get_metrics] entering method")
    
    METRICS = [] 
    for m in PrometheusTool.instance().metrics.values():
        METRICS.append("Metric '{}' of type '{}' represents {}".format(m['name'], m['type'], m['description'].lower()))
    return '\n'.join(METRICS)

@tool
def get_metric_value (query: str) -> str:
    """Return result of input promql query over SOCIB prometheus"""
    logging.debug("[get_metrics] entering method")

    VALUE = PrometheusTool.instance().do_query(query)
    return VALUE