"""Builds the Azure OpenAI-backed services every other module shares —
one chat connector, one embedding connector, one Kernel factory."""
from semantic_kernel import Kernel  # The Semantic Kernel "engine" that holds AI services and plugins together.
from semantic_kernel.connectors.ai.open_ai import AzureChatCompletion, AzureTextEmbedding  # Ready-made connectors for Azure's chat and embedding models.
from app.config import get_settings  # Our own function for reading API keys and model names.


def azure_chat(service_id: str = "chat") -> AzureChatCompletion:  # Creates the connection to the chat model that writes answers.
    s = get_settings()  # Grabs the configuration values (keys, endpoint, model names).
    return AzureChatCompletion(  # Builds the chat connector object.
        service_id=service_id,  # A short label so the kernel can refer to this service by name.
        deployment_name=s.azure_openai_model,  # Which chat model deployment to talk to.
        endpoint=s.azure_openai_endpoint,  # The web address of the Azure OpenAI resource.
        api_key=s.azure_openai_api_key,  # The secret key that proves we're allowed to call it.
        api_version=s.azure_openai_api_version,  # Which version of the Azure API to use.
    )


def azure_embedding() -> AzureTextEmbedding:  # Creates the connection to the model that turns text into number vectors.
    s = get_settings()  # Grabs the same configuration values again (cached, so it's cheap).
    return AzureTextEmbedding(  # Builds the embedding connector object.
        deployment_name=s.azure_openai_embedding_model,  # Which embedding model deployment to talk to.
        endpoint=s.azure_openai_endpoint,  # The web address of the Azure OpenAI resource.
        api_key=s.azure_openai_api_key,  # The secret key for authentication.
        api_version=s.azure_openai_api_version,  # Which version of the Azure API to use.
    )


def build_kernel() -> Kernel:  # Creates a fresh Semantic Kernel with the chat model already plugged in.
    kernel = Kernel()  # Makes an empty kernel — no AI services or plugins yet.
    kernel.add_service(azure_chat())  # Registers the chat model so the agent can generate replies.
    return kernel  # Hands the ready-to-use kernel back to the caller.
