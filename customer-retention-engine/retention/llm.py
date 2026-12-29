"""Optional LangChain model integration.

Credentials are never stored in the project. Remote calls are explicit opt-in.
Both support extraction and retention drafting use the same beginner-friendly
LCEL pattern: ChatPromptTemplate | ChatOpenAI | PydanticOutputParser.
"""
import json
import os
from typing import TypeVar
from pydantic import BaseModel
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import PydanticOutputParser

T = TypeVar('T', bound=BaseModel)


class LLMClient:
    def __init__(self):
        self.base = os.getenv('LLM_BASE_URL', 'https://api.openai.com/v1').rstrip('/')
        self.key = os.getenv('OPENAI_API_KEY', '')
        self.model = os.getenv('LLM_MODEL', '')
        if not self.key or not self.model:
            raise ValueError('Set OPENAI_API_KEY and LLM_MODEL before enabling remote LLM calls.')

    def _chat_model(self):
        # ChatOpenAI works with OpenAI-compatible chat-completions endpoints.
        # Create the model lazily: the default offline demo never makes a call.
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(
            model=self.model,
            api_key=self.key,
            base_url=self.base,
            timeout=45,
            max_retries=1,
        )

    def structured(self, schema: type[T], system: str, data: dict) -> T:
        """Ask the model for JSON and validate the output with a Pydantic schema."""
        parser = PydanticOutputParser(pydantic_object=schema)

        # Templates keep trusted instructions separate from untrusted input.
        # Customer messages are serialized as data in the human message.
        prompt = ChatPromptTemplate.from_messages([
            ('system', '{instructions}\n\n{format_instructions}'),
            ('human', '{payload}'),
        ])

        # The pipe operator composes prompt -> model -> parser (LCEL).
        # JSON mode is requested at the provider, then Pydantic checks the result.
        model = self._chat_model().bind(response_format={'type': 'json_object'})
        chain = prompt | model | parser
        return chain.invoke({
            'instructions': system,
            'format_instructions': parser.get_format_instructions(),
            'payload': json.dumps(data, ensure_ascii=False),
        })

    def embed(self, texts):
        """Optional semantic embeddings; local TF-IDF FAISS is the default."""
        model = os.getenv('EMBEDDING_MODEL')
        if not model:
            raise ValueError('Set EMBEDDING_MODEL to use remote embeddings.')
        # Use the same LangChain provider integration for embeddings.
        from langchain_openai import OpenAIEmbeddings
        embeddings = OpenAIEmbeddings(
            model=model,
            api_key=self.key,
            base_url=self.base,
            timeout=45,
            max_retries=1,
        )
        return embeddings.embed_documents(texts)
