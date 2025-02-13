import os
import openai
import sys

from dotenv import load_dotenv, find_dotenv
from langchain.embeddings.openai import OpenAIEmbeddings
from langchain.vectorstores import Chroma
from langchain.chat_models import ChatOpenAI
from langchain.retrievers.document_compressors import LLMChainExtractor
from langchain.retrievers import ContextualCompressionRetriever
from langchain.chains import RetrievalQA

#Langchain token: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

def pretty_print_docs(docs):
    print(f"\n{'-' * 100}\n".join([f"Document {i+1}:\n\n" + d.page_content for i, d in enumerate(docs)]))


sys.path.append('../..')

_ = load_dotenv(find_dotenv()) # read local .env file

# Secret Key: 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
openai.api_key  = os.environ['OPENAI_API_KEY']

persist_directory = 'data/chroma/'
embedding = OpenAIEmbeddings()
vectordb = Chroma(
    persist_directory=persist_directory,
    embedding_function=embedding
)
print(vectordb._collection.count())

question = "what are the strategic objectives of the SOCIB strategic plan?"
#docs_mmr = vectordb.max_marginal_relevance_search(question,k=10, fetch_k=20)
llm = ChatOpenAI(temperature=0, model="gpt-3.5-turbo")

os.environ["LANGCHAIN_TRACING_V2"] = "true"
os.environ["LANGCHAIN_ENDPOINT"] = "https://api.langchain.plus"
os.environ["LANGCHAIN_API_KEY"] = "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"
qa_chain = RetrievalQA.from_chain_type(
    llm,
    retriever=vectordb.as_retriever(),
    chain_type="refine"
)
result = qa_chain({"query": question})

print(result["result"])
exit()
compressor = LLMChainExtractor.from_llm(llm)
compression_retriever = ContextualCompressionRetriever(
    base_compressor=compressor,
    base_retriever=vectordb.as_retriever()
)
compressed_docs = compression_retriever.get_relevant_documents(question)
pretty_print_docs(compressed_docs)