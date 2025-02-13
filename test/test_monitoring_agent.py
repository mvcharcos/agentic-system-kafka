#!/usr/bin/env python3 
# -*- coding: utf-8 -*-

import os
import unittest

from dotenv import load_dotenv

from langchain.agents import initialize_agent
from langchain.agents import AgentType
from langchain.agents import Tool
from langchain.chains import LLMChain
from langchain.chains import ConversationChain
from langchain.memory import ConversationBufferMemory
from langchain.prompts import PromptTemplate

from langchain_community.agent_toolkits.load_tools import load_tools
from langchain_community.llms import FakeListLLM

from langchain_experimental.tools import PythonREPLTool

from langchain_google_genai import ChatGoogleGenerativeAI

from socib.llm.tools import gitlab
from socib.llm.tools import prometheus

class TestMonitoringTool(unittest.TestCase):

    @unittest.skip("not relevent now")
    def test_assembly_chain (self):
        #tools = load_tools(["python_repl"])
        tools = [PythonREPLTool()]
        responses = ["Action: Python_REPL\nAction Input: print(2 + 2)", "Final Answer: 4"]
        llm = FakeListLLM(responses=responses)

        agent = initialize_agent(
            tools=tools, 
            llm=llm, 
            agent=AgentType.ZERO_SHOT_REACT_DESCRIPTION, 
            verbose=True
        )
        agent.run("whats 2 + 2")
        self.assertTrue(True)

    @unittest.skip("not relevent now")
    def test_assembly_chain_GEMINI_GITLAB (self):

        # Initialize  [Gemini Model](https://ai.google.dev/gemini-api/docs/models/gemini)
        llm = ChatGoogleGenerativeAI(
            model="gemini-2.0-flash-lite-preview-02-05",
            google_api_key=os.environ.get("GOOGLE_GEMINI_KEY", default="CREATE_ENV_VAR_GOOGLE_GEMINI_KEY"),
            temperature=0.7
        )

        prompt = PromptTemplate(
             input_variables=["project"],
             template="Write a comprehensive analysis about project {project}"
        )

        tools = [gitlab.get_projects, gitlab.get_project_id, gitlab.get_project_details]

        agent = initialize_agent(
            tools, 
            llm, 
            agent=AgentType.STRUCTURED_CHAT_ZERO_SHOT_REACT_DESCRIPTION,
            verbose=True
        )
        question = prompt.format(project="docker-telemetry")
        agent.run(question)
        
        self.assertTrue(True)

    def test_prometheus (self):

        llm = ChatGoogleGenerativeAI(
            model="gemini-2.0-flash-lite-preview-02-05",
            google_api_key=os.environ.get("GOOGLE_GEMINI_KEY", default="CREATE_ENV_VAR_GOOGLE_GEMINI_KEY"),
            temperature=0.7
        )

        tools = [prometheus.get_metrics, prometheus.get_metric_value]

        agent = initialize_agent(
            tools, 
            llm, 
            agent=AgentType.STRUCTURED_CHAT_ZERO_SHOT_REACT_DESCRIPTION,
            verbose=True
        )

        knowledge = agent.invoke("List all metrics in prometheus SOCIB")
        prompt = PromptTemplate(
             input_variables=["question"],
             template="""
                SOCIB prometheus provides following metrics:
                {knowledge}

                Use knowledge of the metrics in prometheus SOCIB to build and execute the proper promql query to answer the question. 
                Filter host by labels 'host'.
                Filter container by label 'name'.

                Question: {question}
            """
        )
        queries = [
            "What is current CPU load in docker07",
            "What is the instance with upper CPU load?",
            "What is the instance with less free storage space in mount point '/'",
            "What is the memory cpu consumption of container which name conntais 'cadvisor'"
        ]
        for p in queries:
           print(agent.invoke(prompt.format(knowledge=knowledge, question=p)))
        
        self.assertTrue(True)

if __name__ == '__main__':
    load_dotenv()

    unittest.main(verbosity=2)