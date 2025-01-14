#!/usr/bin/env bash

MY_PWD=`pwd`
MY_CWD=`dirname "$0"`

cd $MY_CWD/..; pip3 install -e . ; cd $MY_PWD
