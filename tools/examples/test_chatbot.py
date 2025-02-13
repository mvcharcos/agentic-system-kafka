import os
import openai
import sys

from dotenv import load_dotenv, find_dotenv
from langchain.embeddings.openai import OpenAIEmbeddings
from langchain.vectorstores import Chroma
from langchain.prompts import PromptTemplate
from langchain.chat_models import ChatOpenAI
from langchain.retrievers.document_compressors import LLMChainExtractor
from langchain.retrievers import ContextualCompressionRetriever
from langchain.chains import RetrievalQA
from langchain.memory import ConversationBufferMemory
from langchain.chains import ConversationalRetrievalChain

sys.path.append('../..')

_ = load_dotenv(find_dotenv()) # read local .env file

# Secret Key: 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
openai.api_key  = os.environ['OPENAI_API_KEY']

os.environ["LANGCHAIN_TRACING_V2"] = "true"
os.environ["LANGCHAIN_ENDPOINT"] = "https://api.langchain.plus"
os.environ["LANGCHAIN_API_KEY"] = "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"

persist_directory = 'data/chroma/'
embedding = OpenAIEmbeddings()
vectordb = Chroma(
    persist_directory=persist_directory,
    embedding_function=embedding
)
llm = ChatOpenAI(model_name="gpt-3.5-turbo", temperature=0)

retriever=vectordb.as_retriever()

memory = ConversationBufferMemory(
    memory_key="chat_history",
    return_messages=True
)

# Run chain
question = "what are the strategic objectives of the SOCIB strategic plan?"
qa_chain = ConversationalRetrievalChain.from_llm(llm,
                                       retriever=retriever,
                                       memory=memory)


result = qa_chain({"question": question})
print(result["answer"])

new_question = "There should be 6 strategic objectives. Could you write all of them please?"
result = qa_chain({"question": new_question})
print(result["answer"])