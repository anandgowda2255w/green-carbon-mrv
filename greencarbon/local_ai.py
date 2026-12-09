import os
from ollama import Client


def client():
    return Client(host=os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434"), timeout=120)
