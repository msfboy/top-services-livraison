FROM python:3.13-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

ENV PYTHONUNBUFFERED=1
EXPOSE 5060

CMD ["sh", "-c", "gunicorn --bind 0.0.0.0:${PORT:-5060} --workers 2 --threads 4 --timeout 60 app:app"]
