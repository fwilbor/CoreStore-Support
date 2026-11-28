import os
from dotenv import load_dotenv
from openai import OpenAI

# Load environment variables
load_dotenv()

# Verify that our API key exists
if not os.getenv("OPENAI_API_KEY"):
    raise RuntimeError("OpenAI API key is missing.")

# Initialize the OpenAI client
client = OpenAI()

# Send our first request
response = client.responses.create(
    model=os.getenv("OPENAI_MODEL", "gpt-6.2-astra"),
    input="Introduce yourself as the CoreStore AI business assistant.",
    max_output_tokens=300,
    store=False
)

# Display the model's response
print(response.output_text)
