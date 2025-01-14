#!/usr/bin/env python3 
# -*- coding: utf-8 -*-

import logging
import os

import coloredlogs

from datetime import datetime, timedelta
from timeit import default_timer as timer
from operator import itemgetter


from langchain import hub
from langchain.agents import AgentExecutor, tool
from langchain.agents.output_parsers import XMLAgentOutputParser
from langchain.agents.format_scratchpad.openai_tools import format_to_openai_tool_messages
from langchain.agents.output_parsers.openai_tools import OpenAIToolsAgentOutputParser
from langchain.chains import LLMChain
from langchain.chains.combine_documents import create_stuff_documents_chain
from langchain.chains import create_retrieval_chain
from langchain.chains import create_history_aware_retriever
from langchain.chains import GraphCypherQAChain
from langchain.chains import OpenAIModerationChain
from langchain_community.document_loaders import WebBaseLoader
from langchain_community.embeddings import OllamaEmbeddings
from langchain_community.graphs import Neo4jGraph
from langchain_community.llms import Ollama
from langchain_community.vectorstores import AstraDB
from langchain_community.vectorstores import DocArrayInMemorySearch
from langchain_community.vectorstores import FAISS
from langchain_community.vectorstores import Neo4jVector
from langchain_core.documents import Document
from langchain_core.example_selectors import SemanticSimilarityExampleSelector
from langchain_core.globals import set_debug, get_debug
from langchain_core.messages import AIMessage, HumanMessage, get_buffer_string
from langchain_core.output_parsers import JsonOutputParser
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import MessagesPlaceholder
from langchain_core.prompts import FewShotPromptTemplate, PromptTemplate
from langchain_core.runnables import RunnableParallel, RunnablePassthrough, RunnableLambda
from langchain.memory import ConversationBufferMemory
from langchain.prompts import ChatPromptTemplate 
from langchain.prompts.prompt import PromptTemplate
from langchain.prompts import HumanMessagePromptTemplate
from langchain.prompts import SystemMessagePromptTemplate
from langchain.schema import format_document
from langchain.schema import HumanMessage 
from langchain.schema import SystemMessage
from langchain.schema import ChatMessage
from langchain.schema import AIMessage
from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain.tools import DuckDuckGoSearchRun
from langchain.tools.retriever import create_retriever_tool
from langchain.utils.math import cosine_similarity

from langchain_experimental.utilities import PythonREPL

from dotenv import load_dotenv

load_dotenv()

llm = Ollama(base_url=os.environ["OLLAMA_HOST"], model="llama2", verbose=True)

@tool
def search(query):
    """Search things about current events."""
    logging.debug("[search] entering method with param: {}".format(query))
    return "32 degrees"

@tool
def get_word_length (word):
    """Returns the length of a word."""
    return len(word)


def example_hello_world ():
    logging.debug("[example_hello_world] entering method")
    answer = llm.invoke("how can langsmith help with testing?")
    logging.debug("[example_hello_world] {}".format(answer))

def example_embedding ():
    logging.debug("[example_embedding] entering method")
    embedding = OllamaEmbeddings(base_url=os.environ["OLLAMA_HOST"], model="llama2")
    vector = AstraDB.from_documents(
        embedding=embedding,
        token=os.environ.get("ASTRA_DB_APPLICATION_TOKEN"),
        api_endpoint=os.environ.get("ASTRA_DB_API_ENDPOINT"),
        documents=["Mira tu que bien"]
    )
    
    question="Who is Neleus and who is in Neleus' family?"
    docs = vector.similarity_search(question)
    len(docs)

def example_hello_langchain ():
    logging.debug("[example_hello_langchain] entering method")

    prompt = ChatPromptTemplate.from_messages(
        [
            ("system", "You are world class technical documentation writer."),
            ("user", "{input}")
        ]
    )
    output_parser = StrOutputParser()
    chain = prompt | llm | output_parser
    answer = chain.invoke({"input": "how can langsmith help with testing?"})
    print(answer)

def example_retrieval_chain ():
    """
    In order to properly answer the original question ("how can langsmith help with testing?"), we need to provide additional context to the LLM. We can do this via retrieval. Retrieval is useful when you have too much data to pass to the LLM directly. You can then use a retriever to fetch only the most relevant pieces and pass those in.
    """
    logging.debug("[example_retrieval_chain] entering method")

    loader = WebBaseLoader("https://docs.smith.langchain.com/overview")

    documents = loader.load()
    splitter = RecursiveCharacterTextSplitter()
    documents = splitter.split_documents(documents)

    embeddings = OllamaEmbeddings(base_url=os.environ["OLLAMA_HOST"], model="llama2")
    vector = FAISS.from_documents(documents, embeddings)

    prompt = ChatPromptTemplate.from_template("""
        Answer the following question based only on the provided context:

        <context>
        {context}
        </context>

        Question: {input}
    """)
    document_chain = create_stuff_documents_chain(llm, prompt)
    
    answer = document_chain.invoke(
        {
            "input": "how can langsmith help with testing?",
            "context": [Document(page_content="langsmith can let you visualize test results")]
        }
    )

    retriever = vector.as_retriever()
    retrieval_chain = create_retrieval_chain(retriever, document_chain)
    
    answer = retrieval_chain.invoke({"input": "how can langsmith help with testing?"})
    logging.debug("[example_retrieval_chain] {}".format(answer["answer"]))

def example_conversational_chain ():
    """
    In order to properly answer the original question ("how can langsmith help with testing?"), we need to provide additional context to the LLM. We can do this via retrieval. Retrieval is useful when you have too much data to pass to the LLM directly. You can then use a retriever to fetch only the most relevant pieces and pass those in.
    """
    logging.debug("[example_retrieval_chain] entering method")

    loader = WebBaseLoader("https://docs.smith.langchain.com/overview")

    documents = loader.load()
    splitter = RecursiveCharacterTextSplitter()
    documents = splitter.split_documents(documents)

    embeddings = OllamaEmbeddings(base_url=os.environ["OLLAMA_HOST"], model="llama2")
    vector = FAISS.from_documents(documents, embeddings)
    retriever = vector.as_retriever()

    prompt = ChatPromptTemplate.from_messages([
        MessagesPlaceholder(variable_name="chat_history"),
        ("user", "{input}"),
        ("user", "Given the above conversation, generate a search query to look up in order to get information relevant to the conversation")
    ])
    retriever_chain = create_history_aware_retriever(llm, retriever, prompt)
    
    chat_history = [
        HumanMessage(content="Can LangSmith help test my LLM applications?"), 
        AIMessage(content="Yes!")
    ]
    answer = retriever_chain.invoke({
        "chat_history": chat_history,
        "input": "Tell me how"
    })
    
    logging.debug("[example_retrieval_chain] {}".format(answer["answer"]))

def example_simple_chat (): pass
def example_simple_conversation (): pass

def example_simple_LCEL ():
    logging.debug("[example_simple_LCEL] entering method")
    #LangChain Expression Language == LCEL

    prompt = ChatPromptTemplate.from_template("tell me a short joke about {topic}")
    model = llm
    output_parser = StrOutputParser()
    
    chain = prompt | model | output_parser
    answer = chain.invoke({"topic": "ice cream"})
    logging.debug("[example_simple_LCEL] {}".format(answer))

    #step by step
    prompt_value = prompt.invoke({"topic": "ice cream"})
    logging.debug("[example_simple_LCEL] {}".format(prompt_value.to_messages()))
    logging.debug("[example_simple_LCEL] {}".format(prompt_value.to_string()))

    message = model.invoke(prompt_value)
    logging.debug("[example_simple_LCEL] {}".format(message))

    message = output_parser.invoke(message)
    logging.debug("[example_simple_LCEL] {}".format(message))

def example_RAGSearch ():
    logging.debug("[example_simple_LCEL] entering method")

    vectorstore = DocArrayInMemorySearch.from_texts(
        [
            "harrison worked at kensho", 
            "bears like to eat honey"
        ],
        embedding = OllamaEmbeddings(),
    )
    retriever = vectorstore.as_retriever()

    template = """
        Answer the question based only on the following context:
        {context}

        Question: {question}
    """

    prompt = ChatPromptTemplate.from_template(template)
    model = llm
    output_parser = StrOutputParser()

    setup_and_retrieval = RunnableParallel(
        {
            "context": retriever, 
            "question": RunnablePassthrough()
        }
    )
    
    chain = setup_and_retrieval | prompt | model | output_parser
    answer = chain.invoke("where did harrison work?")
    logging.debug("[example_simple_LCEL] {}".format(answer))

async def example_ChainFeatures ():
    logging.debug("[example_ChainFeatures] entering method")
    logging.debug("[example_ChainFeatures] Chain: A unit of work that can be invoked, batched, streamed, transformed and composed")
    status_debug = get_debug() 

    model = llm
    prompt = ChatPromptTemplate.from_template("tell me a joke about {topic}")
    chain = prompt | model

    #input schema: description of the inputs accepted by a Runnable
    logging.debug("[example_ChainFeatures] {}".format(chain.input_schema.schema()))
    logging.debug("[example_ChainFeatures] {}".format(prompt.input_schema.schema()))
    logging.debug("[example_ChainFeatures] {}".format(model.input_schema.schema()))

    logging.debug("[example_ChainFeatures] {}".format(model.output_schema.schema()))
    logging.debug("[example_ChainFeatures] {}".format(prompt.output_schema.schema()))
    logging.debug("[example_ChainFeatures] {}".format(chain.output_schema.schema()))
    
    #stream: 
    answer = ""
    for s in chain.stream({"topic": "bears"}): answer = "{}{}".format(answer, s)
    logging.debug("[example_ChainFeatures] {}".format(answer))
    #invoke
    answern = chain.invoke({"topic": "computer guys"})                
    #batch
    answern = chain.batch([{"topic": "bears"}, {"topic": "cats"}], config={"max_concurrency": 5})

    #async stream
    #async invoke
    answern = await chain.ainvoke({"topic": "computer guys"}) 
    #async batch
    answern = await chain.abatch([{"topic": "bears"}])

    set_debug(True)

    set_debug(status_debug)
    
def example_ParallelChain ():
    logging.debug("[example_ParallelChain] entering method")

    model = llm
    chain1 = ChatPromptTemplate.from_template("tell me a joke about {topic}") | model
    chain2 = ChatPromptTemplate.from_template("write a short (2 line) poem about {topic}") | model

    combined = RunnableParallel(joke=chain1, poem=chain2)
    answer = chain1.invoke({"topic": "bears"})
    answer = chain2.invoke({"topic": "bears"})
    answer = combined.invoke({"topic": "bears"})

    answer = chain1.batch([{"topic": "bears"}, {"topic": "cats"}])
    answer = chain2.batch([{"topic": "bears"}, {"topic": "cats"}])
    answer = combined.batch([{"topic": "bears"}, {"topic": "cats"}])

def example_ParallelBatches ():
    logging.debug("[example_ParallelBatches] entering method")

    model = llm
    chain1 = ChatPromptTemplate.from_template("tell me a joke about {topic}") | model
    chain2 = ChatPromptTemplate.from_template("write a short (2 line) poem about {topic}") | model

    combined = RunnableParallel(joke=chain1, poem=chain2)

    answer = chain1.batch([{"topic": "bears"}, {"topic": "cats"}])
    answer = chain2.batch([{"topic": "bears"}, {"topic": "cats"}])
    answer = combined.batch([{"topic": "bears"}, {"topic": "cats"}])

    logging.debug("[example_ParallelBatches] {}".format(answer))

async def example_Stream ():
    logging.debug("[example_Stream] entering method")

    model = llm
    chunks = []
    for chunk in model.stream("hello. tell me something about yourself"):
        chunks.append(chunk)
    logging.debug("[example_Stream] {}".format(chunk.content))

    chain = (model | JsonOutputParser())  
    for text in chain.stream(
        'output a list of the countries france, spain and japan and their populations in JSON format. Use a dict with an outer key of "countries" which contains a list of countries. Each country should have the key `name` and `population`'
    ):
        logging.debug("[example_Stream] {}".format(text))

def example_cookbook__Prompt_LLM ():
    logging.debug("[example_cookbook__Prompt_LLM] entering method")

    prompt = ChatPromptTemplate.from_template("tell me a joke about {foo}")
    model = llm

    functions = [
        {
            "name": "joke",
            "description": "A joke",
            "parameters": {
                "type": "object",
                "properties": {
                    "setup": {
                        "type": "string", 
                        "description": "The setup for the joke"
                    },
                    "punchline": {
                        "type": "string",
                        "description": "The punchline for the joke",
                    },
                },
                "required": ["setup", "punchline"],
            },
        }
    ]
    chain = prompt | model.bind(
        function_call={"name": "joke"}, 
        functions=functions,
        stop=["\n"]
    ) | JsonOutputParser()

    answer = chain.invoke({"foo": "bears"})

    map_ = RunnableParallel(foo=RunnablePassthrough())
    chain = (
        map_ | 
        prompt | 
        model.bind(function_call={"name": "joke"}, functions=functions) | 
        JsonOutputParser(key_name="setup")
    )
    answer =chain.invoke("bears")

def example_cookbook__RAG ():
    logging.debug("[example_cookbook__RAG] entering method")

    vectorstore = FAISS.from_texts(["harrison worked at kensho"], embedding=OllamaEmbeddings())
    retriever = vectorstore.as_retriever()

    template = """Answer the question based only on the following context:
    {context}

    Question: {question}

    Answer in the following language: {language}
    """
    prompt = ChatPromptTemplate.from_template(template)
    model = llm

    chain = (
        {
            "context": itemgetter("question") | retriever,
            "question": itemgetter("question"),
            "language": itemgetter("language"),} | 
        prompt | 
        model | 
        StrOutputParser()
    )
    answer = chain.invoke({"question": "where did harrison work", "language": "spanish"})

    logging.debug("[example_cookbook__RAG] Conversation example")

    template1 = """
    Given the following conversation and a follow up question, rephrase the follow up question to be a standalone question, in its original language.

    Chat History:
    {chat_history}
    Follow Up Input: {question}
    Standalone question:
    """
    prompt1 = PromptTemplate.from_template(template1)

    template2 = """Answer the question based only on the following context:
    {context}

    Question: {question}
    """
    prompt2 = ChatPromptTemplate.from_template(template2)
    prompt3 = PromptTemplate.from_template(template="{page_content}")


    def _combine_documents(
        docs, document_prompt=prompt3, document_separator="\n\n"
    ):
        doc_strings = [format_document(doc, document_prompt) for doc in docs]
        return document_separator.join(doc_strings)

    inputs = RunnableParallel(
        standalone_question=RunnablePassthrough.assign(chat_history=lambda x: get_buffer_string(x["chat_history"])) | 
        prompt1 | 
        model | 
        StrOutputParser(),)
    
    context = {
        "context": itemgetter("standalone_question") | retriever | _combine_documents,
        "question": lambda x: x["standalone_question"],
    }
    chain = inputs | context | prompt2 | model
    answer = chain.invoke(
        {
            "question": "where did harrison work?",
            "chat_history": [],
        }
    )

    answer = chain.invoke(
        {
            "question": "where did he work?",
            "chat_history": [
                HumanMessage(content="Who wrote this notebook?"),
                AIMessage(content="Harrison"),
            ],
        }
    )

    logging.debug("[example_cookbook__RAG] Memory example")

    memory = ConversationBufferMemory(return_messages=True, output_key="answer", input_key="question")
    loaded_memory = RunnablePassthrough.assign(
        chat_history=RunnableLambda(memory.load_memory_variables) | itemgetter("history"),
    )


    standalone_question = {
        "standalone_question": {
            "question": lambda x: x["question"],
            "chat_history": lambda x: get_buffer_string(x["chat_history"]),
        }
        | prompt3
        | model
        | StrOutputParser(),
    }

    retrieved_documents = {
        "docs": itemgetter("standalone_question") | retriever,
        "question": lambda x: x["standalone_question"],
    }

    final_inputs = {
        "context": lambda x: _combine_documents(x["docs"]),
        "question": itemgetter("question"),
    }

    answer = {
        "answer": final_inputs | prompt2 | model,
        "docs": itemgetter("docs"),
    }
    chain = loaded_memory | standalone_question | retrieved_documents | answer

    inputs = {"question": "where did harrison work?"}
    result = chain.invoke(inputs)

    memory.save_context(inputs, {"answer": result["answer"].content})
    memory.load_memory_variables({})

    inputs = {"question": "but where did he really work?"}
    result = chain.invoke(inputs)

def example_cookbook__MultipleChains ():
    logging.debug("[example_cookbook__MultipleChains] entering method")

    logging.debug("[example_cookbook__MultipleChains] chaining chains")
    prompt1 = ChatPromptTemplate.from_template("what is the city {person} is from?")
    prompt2 = ChatPromptTemplate.from_template("what country is the city {city} in? respond in {language}")

    model = llm

    chain1 = prompt1 | model | StrOutputParser()
    chain2 = (
        {"city": chain1, "language": itemgetter("language")}
        | prompt2
        | model
        | StrOutputParser()
    )
    answer = chain2.invoke({"person": "obama", "language": "spanish"})

    logging.debug("[example_cookbook__MultipleChains] complex chaining chains")
    prompt1 = ChatPromptTemplate.from_template(
        "generate a {attribute} color. Return the name of the color and nothing else:"
    )
    prompt2 = ChatPromptTemplate.from_template(
        "what is a fruit of color: {color}. Return the name of the fruit and nothing else:"
    )
    prompt3 = ChatPromptTemplate.from_template(
        "what is a country with a flag that has the color: {color}. Return the name of the country and nothing else:"
    )
    prompt4 = ChatPromptTemplate.from_template(
        "What is the color of {fruit} and the flag of {country}?"
    )

    model_parser = model | StrOutputParser()

    color_generator = (
        {"attribute": RunnablePassthrough()} 
        | prompt1 
        | {"color": model_parser}
    )
    color_to_fruit = prompt2 | model_parser
    color_to_country = prompt3 | model_parser
    question_generator = (
        color_generator | {"fruit": color_to_fruit, "country": color_to_country} | prompt4
    )

    question = question_generator.invoke("warm")
    answer = model.invoke(question)   

    logging.debug("[example_cookbook__MultipleChains] branch-merge chains")

    planner = (
        ChatPromptTemplate.from_template("Generate an argument about: {input}")
        | model
        | StrOutputParser()
        | {"base_response": RunnablePassthrough()}
    )

    arguments_for = (
        ChatPromptTemplate.from_template(
            "List the pros or positive aspects of {base_response}"
        )
        | model
        | StrOutputParser()
    )
    arguments_against = (
        ChatPromptTemplate.from_template(
            "List the cons or negative aspects of {base_response}"
        )
        | model
        | StrOutputParser()
    )

    final_responder = (
        ChatPromptTemplate.from_messages(
            [
                ("ai", "{original_response}"),
                ("human", "Pros:\n{results_1}\n\nCons:\n{results_2}"),
                ("system", "Generate a final response given the critique"),
            ]
        )
        | model
        | StrOutputParser()
    )

    chain = (
        planner
        | {
            "results_1": arguments_for,
            "results_2": arguments_against,
            "original_response": itemgetter("base_response"),
        }
        | final_responder
    )
    answer = chain.invoke({"input": "scrum"})
    logging.debug("[example_cookbook__MultipleChains] exitting method")

def example_cookbook__Agent ():
    def convert_intermediate_steps(intermediate_steps):
        log = ""
        for action, observation in intermediate_steps:
            log += (
                f"<tool>{action.tool}</tool><tool_input>{action.tool_input}"
                f"</tool_input><observation>{observation}</observation>"
            )
        return log  

    def convert_tools(tools):
        return "\n".join([f"{tool.name}: {tool.description}" for tool in tools])
    
    logging.debug("[example_cookbook__Agent] entering method")

    prompt = hub.pull("hwchase17/xml-agent-convo")
    tool_list = [search]
    model = llm

    agent = (
        {
            "input": lambda x: x["input"],
            "agent_scratchpad": lambda x: convert_intermediate_steps(
                x["intermediate_steps"]
            ),
        }
        | prompt.partial(tools=convert_tools(tool_list))
        | model.bind(stop=["</tool_input>", "</final_answer>"])
        | XMLAgentOutputParser()
    )

    agent_executor = AgentExecutor(agent=agent, tools=tool_list, verbose=True)
    agent_executor.invoke({"input": "whats the weather in New york?"})
    logging.debug("[example_cookbook__Agent] exitting method")

def example_cookbook__CodeGeneration ():
    def _sanitize_output(text):
        _, after = text.split("```python")
        return after.split("```")[0]

    logging.debug("[example_cookbook__CodeGeneration] entering method")
    template = """
    Write some python code to solve the user's problem. 
    Return only python code in Markdown format, e.g.:

    ```python
    ....
    ```
    """
    prompt = ChatPromptTemplate.from_messages([("system", template), ("human", "{input}")])
    model = llm
    chain = prompt | model | StrOutputParser() | _sanitize_output | PythonREPL().run
    answer = chain.invoke({"input": "How to quick sort a list?"})
    logging.debug("[example_cookbook__CodeGeneration] exitting method")

def example_cookbook__DynamicRouting (): 
    def prompt_router(input):
        query_embedding = embeddings.embed_query(input["query"])
        similarity = cosine_similarity([query_embedding], prompt_embeddings)[0]
        most_similar = prompt_templates[similarity.argmax()]
        print("Using MATH" if most_similar == math_template else "Using PHYSICS")
        return PromptTemplate.from_template(most_similar)

    logging.debug("[example_cookbook__DynamicRouting] entering method")

    physics_template = """
        You are a very smart physics professor. \
        You are great at answering questions about physics in a concise and easy to understand manner. \
        When you don't know the answer to a question you admit that you don't know.

        Here is a question:
        {query}
    """

    math_template = """
        You are a very good mathematician. You are great at answering math questions. \
        You are so good because you are able to break down hard problems into their component parts, \
        answer the component parts, and then put them together to answer the broader question.

        Here is a question:
        {query}
    """

    embeddings = OllamaEmbeddings()

    prompt_templates = [physics_template, math_template]
    prompt_embeddings = embeddings.embed_documents(prompt_templates)

    model = llm
    chain = (
        {"query": RunnablePassthrough()}
        | RunnableLambda(prompt_router)
        | model
        | StrOutputParser()
    )

    answer = chain.invoke("What's a black hole")
    answer = chain.invoke("What's a path integral")

    logging.debug("[example_cookbook__DynamicRouting] exitting method")

def example_cookbook__Memory ():
    logging.debug("[example_cookbook__Memory] entering method")

    model = llm
    prompt = ChatPromptTemplate.from_messages(
        [
            ("system", "You are a helpful chatbot"),
            MessagesPlaceholder(variable_name="history"),
            ("human", "{input}"),
        ]
    )

    memory = ConversationBufferMemory(return_messages=True)
    memory.load_memory_variables({})

    chain = (
        RunnablePassthrough.assign(
            history=RunnableLambda(memory.load_memory_variables) | itemgetter("history")
        )
        | prompt
        | model
    )

    inputs = {"input": "hi im bob"}
    answer = chain.invoke(inputs)
    memory.save_context(inputs, {"output": answer})

    memory.load_memory_variables({})

    inputs = {"input": "whats my name"}
    answer = chain.invoke(inputs)
    logging.debug("[example_cookbook__Memory] exitting method")

def example_cookbook__Moderation ():
    logging.debug("[example_cookbook__Moderation] entering method")

    moderate = OpenAIModerationChain()

    model = llm
    prompt = ChatPromptTemplate.from_messages([("system", "repeat after me: {input}")])

    chain = prompt | model
    answer = chain.invoke({"input": "you are stupid"})

    moderated_chain = chain | moderate
    answer = moderated_chain.invoke({"input": "you are stupid"})

    logging.debug("[example_cookbook__Moderation] exitting method")

def example_cookbook__Tools ():
    logging.debug("[example_cookbook__Tools] entering method")

    search = DuckDuckGoSearchRun()
    template = """
        turn the following user input into a search query for a search engine:

        {input}
    """
    prompt = ChatPromptTemplate.from_template(template)

    model = llm

    chain = prompt | model | StrOutputParser() | search
    answer = chain.invoke({"input": "I'd like to figure out what is the best boxer all times"})

    logging.debug("[example_cookbook__Tools] exitting method")

def example_usecases_Graph ():
    logging.debug("[example_usecases_Graph] entering method")

    graph = Neo4jGraph()

    movies_query = """
        LOAD CSV WITH HEADERS FROM 
        'https://raw.githubusercontent.com/tomasonjo/blog-datasets/main/movies/movies_small.csv'
        AS row

        MERGE (m:Movie {id:row.movieId})
            SET m.released = date(row.released),
                m.title = row.title,
                m.imdbRating = toFloat(row.imdbRating)

        FOREACH (director in split(row.director, '|') | 
            MERGE (p:Person {name:trim(director)})
            MERGE (p)-[:DIRECTED]->(m))

        FOREACH (actor in split(row.actors, '|') | 
            MERGE (p:Person {name:trim(actor)})
            MERGE (p)-[:ACTED_IN]->(m))

        FOREACH (genre in split(row.genres, '|') | 
            MERGE (g:Genre {name:trim(genre)})
            MERGE (m)-[:IN_GENRE]->(g))
    """
    graph.query(movies_query)

    graph.refresh_schema()
    logging.debug("[example_usecases_Graph] {}".format(graph.schema))

    chain = GraphCypherQAChain.from_llm(graph=graph, llm=llm, verbose=True)
    response = chain.invoke({"query": "What was the cast of the Casino?"})

    chain = GraphCypherQAChain.from_llm(graph=graph, llm=llm, verbose=True, validate_cypher=True)
    response = chain.invoke({"query": "What was the cast of the Casino?"})

    #Prompting strategies

    chain = GraphCypherQAChain.from_llm(graph=graph, llm=llm, exclude_types=["Genre"], verbose=True)

    #Prompting strategy: Few-shot examples
    examples = [
        {
            "question": "How many artists are there?",
            "query": "MATCH (a:Person)-[:ACTED_IN]->(:Movie) RETURN count(DISTINCT a)",
        },
        {
            "question": "Which actors played in the movie Casino?",
            "query": "MATCH (m:Movie {{title: 'Casino'}})<-[:ACTED_IN]-(a) RETURN a.name",
        },
        {
            "question": "How many movies has Tom Hanks acted in?",
            "query": "MATCH (a:Person {{name: 'Tom Hanks'}})-[:ACTED_IN]->(m:Movie) RETURN count(m)",
        },  
    ]

    example_prompt = PromptTemplate.from_template("User input: {question}\nCypher query: {query}")
    prompt = FewShotPromptTemplate(
        examples=examples[:5],
        example_prompt=example_prompt,
        prefix="You are a Neo4j expert. Given an input question, create a syntactically correct Cypher query to run.\n\nHere is the schema information\n{schema}.\n\nBelow are a number of examples of questions and their corresponding Cypher queries.",
        suffix="User input: {question}\nCypher query: ",
        input_variables=["question", "schema"],
    )

    p = prompt.format(question="How many artists are there?", schema="foo")
    logging.debug("[example_usecases_Graph] {}".format(p))

    ### Dynamic few-shot examples: If we have enough examples
    example_selector = SemanticSimilarityExampleSelector.from_examples(
        examples,
        OllamaEmbeddings(),
        Neo4jVector,
        k=5,
        input_keys=["question"],
    )
    example_selector.select_examples({"question": "how many artists are there?"})

    prompt = FewShotPromptTemplate(
        example_selector=example_selector,
        example_prompt=example_prompt,
        prefix="You are a Neo4j expert. Given an input question, create a syntactically correct Cypher query to run.\n\nHere is the schema information\n{schema}.\n\nBelow are a number of examples of questions and their corresponding Cypher queries.",
        suffix="User input: {question}\nCypher query: ",
        input_variables=["question", "schema"],
    )

    p = prompt.format(question="how many artists are there?", schema="foo")

    logging.debug("[example_usecases_Graph] exitting method")
    logging.debug("[example_usecases_Graph] {}".format(p))

def example_concept_Agent ():
        logging.debug("[example_concept_Agent] entering method")
        logging.debug("[example_concept_Agent] exitting method")

def example_concept_CustomAgent ():
    logging.debug("[example_concept_CustomAgent] entering method")
    model = llm
    tools = [get_word_length]
    prompt = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                "You are very powerful assistant, but don't know current events",
            ),
            ("user", "{input}"),
            MessagesPlaceholder(variable_name="agent_scratchpad"),
        ]
    )
    model_with_tools = model.bind_tools(tools)

    agent = (
        {
            "input": lambda x: x["input"],
            "agent_scratchpad": lambda x: format_to_openai_tool_messages(
                x["intermediate_steps"]
            ),
        }
        | prompt
        | model_with_tools
        | OpenAIToolsAgentOutputParser()
    )
    agent_executor = AgentExecutor(agent=agent, tools=tools, verbose=True)
    list(agent_executor.stream({"input": "How many letters in the word eudca"}))

    logging.debug("[example_concept_CustomAgent] exitting method")

def main (): 
    logging.debug("[main] entering method")

    main_start = timer()

    for example in [
        #example_hello_world, 
        #example_embedding, 
        #example_hello_langchain,
        #example_retrieval_chain,
        #example_conversational_chain:
        #example_simple_LCEL,
        #example_RAGSearch,
        #example_ChainFeatures,
        #example_ParallelChain,
        #example_ParallelBatches,
        #example_Stream,

        #https://python.langchain.com/docs/expression_language/cookbook/
        #example_cookbook__Prompt_LLM,
        #example_cookbook__RAG,
        #example_cookbook__MultipleChains,
        #example_cookbook__Agent,
        #example_cookbook__CodeGeneration,
        #example_cookbook__DynamicRouting,
        #example_cookbook__Memory,
        #example_cookbook__Moderation,
        #example_cookbook__Tools,

        #https://python.langchain.com/docs/use_cases
        #example_usecases_Graph,

        example_concept_Agent,
        example_concept_CustomAgent,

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