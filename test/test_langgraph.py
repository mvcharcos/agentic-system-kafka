#!/usr/bin/env python3 
# -*- coding: utf-8 -*-

import os
import random
import unittest

from typing import Annotated
from typing import Literal
from typing_extensions import TypedDict

from dotenv import load_dotenv

from langgraph.graph import StateGraph
from langgraph.graph.message import add_messages
from langgraph.graph import StateGraph, START, END


from langchain.agents import initialize_agent
from langchain.agents import AgentType
from langchain.agents import Tool
from langchain.chains import LLMChain
from langchain.chains import ConversationChain
from langchain.memory import ConversationBufferMemory
from langchain.prompts import PromptTemplate
from langchain_google_genai import ChatGoogleGenerativeAI

from langchain_core.messages import AnyMessage
from langchain_core.messages import AIMessage
from langchain_core.messages import HumanMessage

from langchain_community.agent_toolkits.load_tools import load_tools
from langchain_community.llms import FakeListLLM

from socib.llm.tools import gitlab_agent
from socib.llm.tools import prometheus
from socib.llm.tools import alertmanager


llm = ChatGoogleGenerativeAI(
    model="gemini-2.0-flash-lite-preview-02-05",
    google_api_key=os.environ.get("GOOGLE_GEMINI_KEY", default="CREATE_ENV_VAR_GOOGLE_GEMINI_KEY"),
    temperature=0.7
)

class State(TypedDict):
    messages: list[AnyMessage]

def node_gitlab (state: State):
    if node_gitlab.agent is None:
        gitlab_tools = [
            gitlab.get_projects, 
            gitlab.get_project_id, 
            gitlab.get_project_details,
        ]
        node_gitlab.agent = initialize_agent(
            gitlab_tools, 
            llm, 
            agent=AgentType.STRUCTURED_CHAT_ZERO_SHOT_REACT_DESCRIPTION,
            verbose=True
        )
    
    messages = state["messages"]
    response = node_gitlab.agent.invoke(messages)
    return {"messages": messages + [response]}

node_gitlab.agent = None

def node_prometheus (state: State):
    if node_prometheus.agent is None:
        prometheus_tools = [
            prometheus.get_metrics,
            prometheus.get_metric_value,
        ]
        node_prometheus.agent = initialize_agent(
            prometheus_tools, 
            llm, 
            agent=AgentType.STRUCTURED_CHAT_ZERO_SHOT_REACT_DESCRIPTION,
            verbose=True
        )
    
    messages = state["messages"]
    response = node_prometheus.agent.invoke(messages)
    return {"messages": messages + [response]}

node_prometheus.agent = None

def node_alertmanager (state: State):
    if node_alertmanager.agent is None:
        alertmanager_tools = [
            alertmanager.get_alerts,
            alertmanager.post_alert,
        ]
        node_alertmanager.agent = initialize_agent(
            alertmanager_tools, 
            llm, 
            agent=AgentType.STRUCTURED_CHAT_ZERO_SHOT_REACT_DESCRIPTION,
            verbose=True
        )

    messages = state["messages"]
    response = node_alertmanager.agent.invoke(messages)
    return {"messages": messages + [response]}

node_alertmanager.agent = None

def route(state: State) -> Literal["node_prometheus", END]:
    if random.randint(1,10) % 1:
        return END
    else:
        return "node_prometheus"

class TestLangGraph (unittest.TestCase):

    def test_assembly_chain (self):

        builder = StateGraph(State)

        builder.add_node(node_gitlab)
        builder.add_node(node_prometheus)
        builder.add_node(node_alertmanager)

        builder.add_edge(START, "node_gitlab")
        builder.add_conditional_edges("node_gitlab", route)
        builder.add_edge("node_prometheus", "node_alertmanager")
        builder.add_edge("node_alertmanager", END)

        graph = builder.compile()

        questions = ["Exists alerts now?"]
        for question in questions:
            answer = graph.invoke({"messages": [question]})

        return self.assertTrue(True)

if __name__ == '__main__':
    load_dotenv()

    unittest.main(verbosity=2)