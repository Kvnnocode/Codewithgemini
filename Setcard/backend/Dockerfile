FROM python:3.11-slim

WORKDIR /app
COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY app /app/app

ENV HOST=0.0.0.0
ENV PORT=8000

CMD ["python","-m","app.main"]
