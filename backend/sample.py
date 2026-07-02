import os
from dotenv import load_dotenv
from openai import OpenAI

# Load the environment variables from the .env file
load_dotenv()

# Initialize the OpenAI client (it automatically picks up the OPENAI_API_KEY env variable)
client = OpenAI()

# Make a request using the Responses API or Chat Completions API
response = client.chat.completions.create(
    model="gpt-4o-mini",
    messages=[
        {"role": "user", "content": "Explain the concept of an API in one sentence."}
    ],
    max_tokens=50
)

# Print the model's response
print(response.choices[0].message.content)