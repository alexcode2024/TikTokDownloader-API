from typing import Literal

from .base import APIModel


class HotQuery(APIModel):
    board: Literal["hot", "entertainment", "society", "challenge", "all"] = "hot"
