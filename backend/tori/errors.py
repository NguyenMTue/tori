"""OpenAPI shape of 422 bodies that routes raise themselves.

Pydantic rejections keep the list of issues from main.validation_error; a route that
refuses an input on its own sends a code ({"code": ...}) or a sentence instead.
"""

from typing import Any

from pydantic import BaseModel


class Issue(BaseModel):
    type: str
    loc: list[str | int]
    msg: str


class Code(BaseModel):
    code: str


class Unprocessable(BaseModel):
    detail: list[Issue] | Code | str


unprocessable: dict[int | str, dict[str, Any]] = {422: {"model": Unprocessable}}
