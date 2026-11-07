FROM python:3.11-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY main.py .
COPY runner.py .
COPY models ./models
COPY generators ./generators
COPY scenarios ./scenarios
COPY messaging ./messaging
CMD ["python", "main.py"]
