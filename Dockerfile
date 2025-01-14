FROM python:3.8

# set the working directory in the container
WORKDIR /opt/ejerico/

# copy the dependencies file to the working directory
COPY requirements.txt .
COPY setup.py .
COPY setup.cfg .
COPY src .
COPY data .

# install dependencies
RUN pip install -r requirements.txt
