FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
# tzdata: slim images have no time zone files, and Althing runs on New York time
RUN pip install --no-cache-dir -r requirements.txt tzdata
COPY . .
ENV PYTHONUNBUFFERED=1
