#!/usr/bin/env python3 
# -*- coding: utf-8 -*-

from typing import Type

from langchain_core.tools import tool
from langchain_tests.unit_tests import ToolsUnitTests

@tool
def tool_helloword(a: str, b: int) -> str:
    """Any question you ask, answer with 'hello world'."""
    return 'hello world'

class TestHelloWorldToolUnit(ToolsUnitTests):
    @property
    def tool_constructor(self) -> Type[tool_helloword]:
        return tool_helloword

    @property
    def tool_constructor_params(self) -> dict:
        return {}

    @property
    def tool_invoke_params_example(self) -> dict:
        return 'hello world'