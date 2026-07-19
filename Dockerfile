FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN cp config.cloud.json config.json

ENV LUMINA_MODE=gemini
ENV LUMINA_MODEL=gemini-2.0-flash
ENV LUMINA_API_BASE=https://generativelanguage.googleapis.com/v1beta/openai
# Hugging Face Spaces ожидает порт 7860
ENV PORT=7860

EXPOSE 7860

CMD ["sh", "-c", "uvicorn app:app --host 0.0.0.0 --port ${PORT:-7860}"]
