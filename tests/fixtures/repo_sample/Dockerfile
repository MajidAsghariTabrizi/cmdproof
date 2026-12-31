FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir requests
RUN ["pytest", "--verbsoe"]
CMD ["python", "-m", "app"]
