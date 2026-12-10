FROM python:3.14.8-slim

WORKDIR /app

# install the Redis client once when the image builds, not every time the container starts
RUN pip install --no-cache-dir --root-user-action=ignore redis==8.1.0

COPY chatbot.py .

CMD ["python", "chatbot.py"]
