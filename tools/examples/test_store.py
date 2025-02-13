import os
import openai
import sys

from dotenv import load_dotenv, find_dotenv
from langchain.document_loaders import PyPDFLoader
from langchain.text_splitter import RecursiveCharacterTextSplitter, CharacterTextSplitter, TokenTextSplitter
from langchain.embeddings.openai import OpenAIEmbeddings
from langchain.vectorstores import Chroma

sys.path.append('../..')

_ = load_dotenv(find_dotenv()) # read local .env file

# Secret Key: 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
openai.api_key  = os.environ['OPENAI_API_KEY']

# Load a document
# Load PDF
loaders = [
    # Duplicate documents on purpose - messy data
    PyPDFLoader("Strategic_Plan_SOCIB_2021_2024.pdf")
]

# Load documents
docs = []
for loader in loaders:
    pages = loader.load()
    docs.extend(pages)

# Split documents
text_splitter = TokenTextSplitter(
    chunk_size=10,
    chunk_overlap=0
)
text_splitter = CharacterTextSplitter(
    separator="\n",
    chunk_size=1000,
    chunk_overlap=150,
    length_function=len
)
text_splitter = RecursiveCharacterTextSplitter(
    chunk_size = 1500,
    chunk_overlap = 150
)

splits = text_splitter.split_documents(docs)

# Create embedings
embedding = OpenAIEmbeddings()

# Create vector store
persist_directory = 'data/chroma/'
#get_ipython().system('rm -rf ./data/chroma  # remove old database files if any')
vectordb = Chroma.from_documents(
    documents=splits,
    embedding=embedding,
    persist_directory=persist_directory
)
print(vectordb._collection.count())

